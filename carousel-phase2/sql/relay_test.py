"""Outbox relay against a disposable real Postgres 16. Needs only Docker and Python 3.

Run: python relay_test.py   (writes test-output.txt next to this file)
"""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import subprocess
import threading
import time
import uuid

HERE = Path(__file__).resolve().parent
CONTAINER = 'outbox-pg-' + uuid.uuid4().hex[:12]
REPORT = []
DELIVERIES = []  # (message_id, result) for every POST the receipt service answered


def report(message):
    print(message, flush=True)
    REPORT.append(message)


def docker(*args, data=None):
    result = subprocess.run(['docker', *args], input=data, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=45)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def psql_args(app, db='postgres'):
    return ['exec', '-i', '-e', 'PGAPPNAME=' + app, CONTAINER, 'psql', '-X', '-qAt',
            '-v', 'ON_ERROR_STOP=1', '-U', 'postgres', '-d', db]


def sql(statement, app='observer', db='postgres'):
    return docker(*psql_args(app, db), data=statement + '\n')


def wait_for(check, description, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(.15)
    raise RuntimeError('Timed out: ' + description)


@contextmanager
def session(name):
    proc = subprocess.Popen(['docker', *psql_args(name)], stdin=subprocess.PIPE,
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
    proc.stdin.write(commands + '\n')
    proc.stdin.flush()


def idle_in_tx(name, prefix):
    return sql(f"SELECT count(*) FROM pg_stat_activity WHERE application_name='{name}' "
               f"AND state='idle in transaction' AND query LIKE '{prefix}%';") == '1'


def pay(order):
    """A committed payment from part 1: ledger + balance + one outbox row."""
    sql(f"""INSERT INTO account(id,currency) VALUES ('a_{order}','usd');
            INSERT INTO checkout_payment VALUES ('{order}','pi_{order}','a_{order}',2500);
            SELECT record_success('evt_{order}','pi_{order}',2500,'usd');""")
    return int(sql(f"SELECT id FROM ledger WHERE order_id='{order}';"))


def claim(proc, name, limit):
    send(proc, f'BEGIN;\nSELECT ledger_id FROM claim_receipts({limit});')
    wait_for(lambda: idle_in_tx(name, 'SELECT ledger_id FROM claim_receipts'), name + ' holds its claim')
    assert sql(f"""SELECT count(*) FROM pg_stat_activity
                   WHERE application_name='{name}' AND cardinality(pg_blocking_pids(pid))>0;""") == '0'


def held(name):
    """Row locks this session holds right now, read from outside with pgrowlocks."""
    rows = sql(f"""SELECT o.ledger_id FROM pgrowlocks('outbox') l
                   JOIN outbox o ON o.ctid = l.locked_row
                   JOIN pg_stat_activity a ON a.pid = ANY(l.pids)
                   WHERE a.application_name='{name}' ORDER BY 1;""")
    return [int(r) for r in rows.split()] if rows else []


def deliver(message_id, order):
    client = HTTPConnection('127.0.0.1', PORT, timeout=15)
    try:
        client.request('POST', '/receipts', json.dumps({'order_id': order}),
                       {'Idempotency-Key': str(message_id), 'Content-Type': 'application/json'})
        response = client.getresponse()
        assert response.status == 200
        return response.read().decode()
    finally:
        client.close()


def relay_send(ids):
    for i in ids:
        deliver(i, sql(f"SELECT payload->>'order_id' FROM outbox WHERE ledger_id={i};"))


def finish(proc, ids):
    send(proc, f"SELECT mark_sent(ARRAY[{','.join(map(str, ids))}]::bigint[]);\nCOMMIT;\n\\q")
    assert proc.wait(timeout=15) == 0


def kill(name):
    assert sql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name='{name}';") == 't'
    wait_for(lambda: sql(f"SELECT count(*) FROM pg_stat_activity WHERE application_name='{name}';") == '0',
             name + ' backend terminated')


def counts(orders):
    names = ','.join(f"'{o}'" for o in orders)
    ledger = int(sql(f"SELECT count(*) FROM ledger WHERE order_id IN ({names});"))
    unsent = int(sql(f"SELECT count(*) FROM outbox o JOIN ledger l ON l.id=o.ledger_id "
                     f"WHERE l.order_id IN ({names}) AND o.sent_at IS NULL;"))
    emails = int(sql(f"SELECT count(*) FROM email_log WHERE order_id IN ({names});", db='receipts'))
    return ledger, unsent, emails


class ReceiptService(BaseHTTPRequestHandler):
    def do_POST(self):
        key = int(self.headers['Idempotency-Key'])
        order = json.loads(self.rfile.read(int(self.headers['Content-Length'])))['order_id']
        result = sql(f"SELECT accept_receipt({key},'{order}');", db='receipts')
        DELIVERIES.append((key, result))
        body = result.encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *unused):
        pass


def send_before_commit():
    """Anti-pattern: the handler emails inside the payment transaction, then crashes."""
    order = 'o_early'
    sql(f"""INSERT INTO account(id,currency) VALUES ('a_{order}','usd');
            INSERT INTO checkout_payment VALUES ('{order}','pi_{order}','a_{order}',2500);""")
    with session('handler') as h:
        send(h, f"BEGIN;\nSELECT record_success('evt_{order}','pi_{order}',2500,'usd');")
        wait_for(lambda: idle_in_tx('handler', 'SELECT record_success'), 'handler applied payment, not committed')
        deliver(900001, order)
        kill('handler')
    ledger, unsent, emails = counts([order])
    assert (ledger, emails) == (0, 1)
    report(f'DEMO send before COMMIT, handler killed: ledger={ledger} emails={emails} (receipt for money never recorded)')


def send_after_commit():
    """Anti-pattern: commit, then email from the handler; it dies in between. The outbox row survives."""
    order = 'o_late'
    pay(order)  # committed; the handler process dies here, before its own email call
    ledger, unsent, emails = counts([order])
    assert (ledger, unsent, emails) == (1, 1, 0)
    report(f'DEMO COMMIT, then handler killed before emailing: ledger={ledger} emails={emails} outbox_unsent={unsent}')
    with session('relay') as r:
        claim(r, 'relay', 10)
        ids = held('relay')
        relay_send(ids)
        finish(r, ids)
    ledger, unsent, emails = counts([order])
    assert (ledger, unsent, emails) == (1, 0, 1)
    report(f'PASS relay sent the waiting outbox row: ledger={ledger} emails={emails} outbox_unsent={unsent}')


def two_relays():
    orders = [f'o_pair_{i}' for i in range(1, 5)]
    for o in orders:
        pay(o)
    with session('relay_a') as a, session('relay_b') as b:
        claim(a, 'relay_a', 2)
        claim(b, 'relay_b', 2)  # asserted above: not blocked by relay_a
        got_a, got_b = held('relay_a'), held('relay_b')
        assert len(got_a) == len(got_b) == 2 and not set(got_a) & set(got_b)
        relay_send(got_a)
        relay_send(got_b)
        finish(a, got_a)
        finish(b, got_b)
    ledger, unsent, emails = counts(orders)
    assert (ledger, unsent, emails) == (4, 0, 4)
    report(f'PASS two relays, SKIP LOCKED: A locked rows {got_a}, B took rows {got_b} without waiting; '
           f'emails={emails} outbox_unsent={unsent}')


def killed_after_send():
    order = 'o_crash'
    entry = pay(order)
    with session('relay_a') as a:
        claim(a, 'relay_a', 10)
        assert held('relay_a') == [entry]
        relay_send([entry])
        kill('relay_a')  # delivered, but mark_sent never committed
    ledger, unsent, emails = counts([order])
    assert (unsent, emails) == (1, 1)
    report(f'PASS relay killed after sending, before mark_sent: emails={emails} outbox_unsent={unsent} (rolled back)')
    with session('relay_b') as b:
        claim(b, 'relay_b', 10)
        assert held('relay_b') == [entry]
        relay_send([entry])
        finish(b, [entry])
    ledger, unsent, emails = counts([order])
    tries = [r for k, r in DELIVERIES if k == entry]
    assert tries == ['emailed', 'duplicate_message'] and (unsent, emails) == (0, 1)
    report(f'PASS retry after crash: deliveries={len(tries)} ({" + ".join(tries)}) emails={emails} outbox_unsent={unsent}')


def killed_before_send():
    order = 'o_early_crash'
    entry = pay(order)
    with session('relay_a') as a:
        claim(a, 'relay_a', 10)
        kill('relay_a')
    with session('relay_b') as b:
        claim(b, 'relay_b', 10)
        assert held('relay_b') == [entry]
        relay_send([entry])
        finish(b, [entry])
    ledger, unsent, emails = counts([order])
    tries = [r for k, r in DELIVERIES if k == entry]
    assert tries == ['emailed'] and (unsent, emails) == (0, 1)
    report(f'PASS relay killed before sending, retried: deliveries={len(tries)} emails={emails} outbox_unsent={unsent}')


def main():
    global PORT
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    docker('run', '--detach', '--name', CONTAINER, '--network', 'none', '--tmpfs', '/var/lib/postgresql/data',
           '-e', 'POSTGRES_HOST_AUTH_METHOD=trust', 'postgres:16')
    try:
        wait_for(lambda: subprocess.run(['docker', 'exec', CONTAINER, 'pg_isready', '-q', '-U', 'postgres'],
                                        capture_output=True).returncode == 0, 'database ready', 45)
        wait_for(lambda: docker('exec', CONTAINER, 'cat', '/proc/1/comm') == 'postgres', 'main postgres server')
        report('PostgreSQL ' + sql('SHOW server_version;') + ' | isolated disposable Docker container | amount=2500 USD minor units')
        sql((HERE / 'webhook.sql').read_text(encoding='utf-8'))
        sql((HERE / 'relay.sql').read_text(encoding='utf-8'))
        sql('CREATE EXTENSION pgrowlocks;')
        sql('CREATE DATABASE receipts;')
        sql((HERE / 'receipts.sql').read_text(encoding='utf-8'), db='receipts')
        with HTTPServer(('127.0.0.1', 0), ReceiptService) as service:
            PORT = service.server_port
            thread = threading.Thread(target=service.serve_forever, daemon=True)
            thread.start()
            try:
                send_before_commit()
                send_after_commit()
                two_relays()
                killed_after_send()
                killed_before_send()
            finally:
                service.shutdown()
                thread.join(10)
    finally:
        docker('rm', '--force', '--volumes', CONTAINER)
        report('CLEANUP disposable container removed')
    (HERE / 'test-output.txt').write_text('\n'.join(REPORT) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
