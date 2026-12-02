"""Disposable real-Postgres integration test, requiring only Docker and Python 3."""
from contextlib import contextmanager
from http.client import HTTPConnection, RemoteDisconnected
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import uuid

HERE = Path(__file__).resolve().parent
CONTAINER = 'carousel-pg-' + uuid.uuid4().hex[:12]
REPORT = []


def report(message):
    print(message, flush=True)
    REPORT.append(message)


def docker(*args, data=None):
    result = subprocess.run(['docker', *args], input=data, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=45)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def psql_args(app):
    return ['exec', '-i', '-e', 'PGAPPNAME='+app, CONTAINER, 'psql', '-X', '-qAt',
            '-v', 'ON_ERROR_STOP=1', '-U', 'postgres', '-d', 'postgres']


def sql(statement, app='observer'):
    return docker(*psql_args(app), data=statement+'\n')


def seed(case):
    sql(f"""INSERT INTO account(id,currency) VALUES ('a_{case}','usd');
            INSERT INTO checkout_payment VALUES ('o_{case}','pi_{case}','a_{case}',2500);""")


def apply_sql(case, event):
    return f"SELECT record_success('evt_{case}_{event}','pi_{case}',2500,'usd');"


def metrics(case, expected):
    row = sql(f"""SELECT (SELECT count(*) FROM inbox WHERE order_id='o_{case}'),
                         (SELECT count(*) FROM ledger WHERE order_id='o_{case}'),
                         balance_minor,
                         (SELECT count(*) FROM outbox JOIN ledger ON ledger.id=outbox.ledger_id
                          WHERE order_id='o_{case}')
                  FROM account WHERE id='a_{case}';""")
    got = tuple(map(int, row.split('|')))
    assert got == expected, (case, got, expected)
    return 'inbox=%d ledger=%d balance_minor=%d outbox=%d' % got


def wait_for(check, description, seconds=30):
    deadline = time.monotonic()+seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(.15)
    raise RuntimeError('Timed out: '+description)


@contextmanager
def worker(session_name):
    proc = subprocess.Popen(['docker', *psql_args(session_name)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding='utf-8', errors='replace')
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.stdin.close()
            proc.wait(timeout=15)
        proc.stdout.close()
        proc.stderr.close()


def send(proc, commands):
    proc.stdin.write(commands+'\n')
    proc.stdin.flush()


def open_winner(proc, case):
    # Keep its transaction open. The observer sees it go idle *inside* that transaction.
    send(proc, 'BEGIN;\n'+apply_sql(case,'a'))
    wait_for(lambda: sql("SELECT count(*) FROM pg_stat_activity WHERE application_name='winner' AND state='idle in transaction' AND query LIKE 'SELECT record_success%';")=='1',
             'winner applied effect inside uncommitted transaction')


def race(case, second_event, wanted_result):
    seed(case)
    with worker('winner') as first, worker('contender') as second:
        open_winner(first,case)
        send(second, 'BEGIN;\n'+apply_sql(case,second_event)+'\nCOMMIT;')
        wait_for(lambda: sql("""SELECT count(*) FROM pg_stat_activity a JOIN pg_stat_activity b
                             ON b.pid=ANY(pg_blocking_pids(a.pid))
                             WHERE a.application_name='contender' AND b.application_name='winner';""")=='1',
                 'contender actually blocked behind winner')
        send(first, 'COMMIT;\n\\q')
        assert first.wait(timeout=15)==0
        assert first.stdout.read().strip()=='applied'
        send(second, '\\q')
        assert second.wait(timeout=15)==0
        assert second.stdout.read().strip()==wanted_result
    counts=metrics(case, (1 if second_event=='a' else 2,1,2500,1))
    report(f'PASS {case}: observed competing backend blocked; applied + {wanted_result}; {counts}')


def crash():
    case='rollback'
    seed(case)
    with worker('winner') as first:
        open_winner(first,case)
        assert sql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name='winner';")=='t'
        wait_for(lambda: sql("SELECT count(*) FROM pg_stat_activity WHERE application_name='winner';")=='0','worker backend terminated')
    report('PASS killed backend before COMMIT: '+metrics(case,(0,0,0,0)))
    assert sql('BEGIN; '+apply_sql(case,'a')+' COMMIT;')=='applied'
    report('PASS successful redelivery after rollback: '+metrics(case,(1,1,2500,1)))


def lost_response():
    case='lost_ack'
    seed(case)
    decisions=[]

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self):
            decisions.append(sql('BEGIN; '+apply_sql(case,'a')+' COMMIT;'))
            if len(decisions)==1:
                self.connection.shutdown(socket.SHUT_RDWR)
                self.close_connection=True
                return
            self.send_response(204)
            self.end_headers()

        def log_message(self, *unused):
            pass

    with HTTPServer(('127.0.0.1',0),Receiver) as receiver:
        thread=threading.Thread(target=receiver.serve_forever, daemon=True)
        thread.start()
        try:
            for i in range(2):
                client=HTTPConnection('127.0.0.1',receiver.server_port,timeout=15)
                try:
                    client.request('POST','/fixture')
                    if i==0:
                        try:
                            client.getresponse()
                        except RemoteDisconnected:
                            report('PASS COMMIT succeeded, HTTP connection closed before status: '+metrics(case,(1,1,2500,1)))
                        else:
                            raise AssertionError('Expected lost HTTP response')
                    else:
                        assert client.getresponse().status==204
                finally:
                    client.close()
        finally:
            receiver.shutdown()
            thread.join(10)
    assert decisions==['applied','duplicate_event']
    report('PASS redelivery returned HTTP 204: '+metrics(case,(1,1,2500,1)))


def main():
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    docker('run','--detach','--name',CONTAINER,'--network','none','--tmpfs','/var/lib/postgresql/data',
           '-e','POSTGRES_HOST_AUTH_METHOD=trust','postgres:16')
    try:
        wait_for(lambda: subprocess.run(['docker','exec',CONTAINER,'pg_isready','-q','-U','postgres'],
                                        capture_output=True).returncode==0, 'database ready',45)
        # The entrypoint's init-time server briefly accepts socket connections; wait for final PID 1.
        wait_for(lambda: docker('exec',CONTAINER,'cat','/proc/1/comm')=='postgres','main postgres server')
        report('PostgreSQL '+sql('SHOW server_version;')+' | isolated disposable Docker container | amount=2500 USD minor units')
        sql((HERE/'webhook.sql').read_text(encoding='utf-8'))
        race('same_event','a','duplicate_event')
        race('distinct_events','b','duplicate_effect')
        crash()
        lost_response()
    finally:
        docker('rm','--force','--volumes',CONTAINER)
        report('CLEANUP disposable container removed')
    (HERE/'test-output.txt').write_text('\n'.join(REPORT)+'\n',encoding='utf-8')


if __name__ == '__main__':
    main()
