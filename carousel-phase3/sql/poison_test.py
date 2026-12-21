"""Poison rows, parking and cleanup against a disposable real Postgres 16. Needs Docker and Python 3.

Run: python poison_test.py   (writes test-output.txt next to this file)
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
CONTAINER = 'poison-pg-' + uuid.uuid4().hex[:12]
REPORT = []
LOG = []          # (ledger_id, outcome) in the order the relay saw them
POISON = set()    # orders the receipt service cannot render
MAX_ATTEMPTS, BASE = 5, '100 milliseconds'


def report(message):
    print(message, flush=True)
    REPORT.append(message)


def docker(*args, data=None):
    result = subprocess.run(['docker', *args], input=data, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=60)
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
        time.sleep(.1)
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


def held():
    rows = sql("""SELECT o.ledger_id FROM pgrowlocks('outbox') l
                  JOIN outbox o ON o.ctid = l.locked_row
                  JOIN pg_stat_activity a ON a.pid = ANY(l.pids)
                  WHERE a.application_name='relay' ORDER BY 1;""")
    return [int(r) for r in rows.split()] if rows else []


def pay(order):
    sql(f"""INSERT INTO account(id,currency) VALUES ('a_{order}','usd');
            INSERT INTO checkout_payment VALUES ('{order}','pi_{order}','a_{order}',2500);
            SELECT record_success('evt_{order}','pi_{order}',2500,'usd');""")
    return int(sql(f"SELECT id FROM ledger WHERE order_id='{order}';"))


def deliver(message_id):
    order = sql(f"SELECT payload->>'order_id' FROM outbox WHERE ledger_id={message_id};")
    client = HTTPConnection('127.0.0.1', PORT, timeout=15)
    try:
        client.request('POST', '/receipts', json.dumps({'order_id': order}),
                       {'Idempotency-Key': str(message_id), 'Content-Type': 'application/json'})
        response = client.getresponse()
        body = response.read().decode()
        return response.status, body
    finally:
        client.close()


def relay_once(claim_sql, on_failure):
    """One relay transaction: claim one row, deliver it, record the outcome, COMMIT.
    Returns the ledger_id handled, or None when nothing was claimable."""
    with session('relay') as r:
        send(r, f'BEGIN;\n{claim_sql}')
        wait_for(lambda: sql("SELECT count(*) FROM pg_stat_activity WHERE application_name='relay' "
                             "AND state='idle in transaction';") == '1', 'relay holds its claim')
        ids = held()
        if not ids:
            send(r, 'ROLLBACK;\n\\q')
            r.wait(timeout=15)
            return None
        entry = ids[0]
        status, body = deliver(entry)
        if status == 200:
            LOG.append((entry, body))
            send(r, f'SELECT mark_sent(ARRAY[{entry}]::bigint[]);\nCOMMIT;\n\\q')
        else:
            LOG.append((entry, f'HTTP {status}'))
            send(r, on_failure(entry, f'HTTP {status}: {body}'))
        assert r.wait(timeout=15) == 0
        return entry


def emails(orders):
    names = ','.join(f"'{o}'" for o in orders)
    return int(sql(f"SELECT count(*) FROM email_log WHERE order_id IN ({names});", db='receipts'))


class ReceiptService(BaseHTTPRequestHandler):
    def do_POST(self):
        key = int(self.headers['Idempotency-Key'])
        order = json.loads(self.rfile.read(int(self.headers['Content-Length'])))['order_id']
        if order in POISON:
            status, body = 500, 'template render failed'
        else:
            status, body = 200, sql(f"SELECT accept_receipt({key},'{order}');", db='receipts')
        data = body.encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *unused):
        pass


def stuck_queue(bad, good):
    """Part 2's relay: claim the oldest unsent row; on failure it rolls back and tries again."""
    for _ in range(10):
        relay_once('SELECT ledger_id FROM claim_receipts(1);', lambda entry, err: 'ROLLBACK;\n\\q')
    tries = [o for e, o in LOG if e == bad]
    assert len(tries) == 10 and emails(good) == 0
    report(f'DEMO part-2 relay, poison row first: 10 loops, row {bad} failed {len(tries)} times, '
           f'emails for the 3 rows behind it={emails(good)}')
    LOG.clear()


def park_and_move_on(bad, good, good_ids):
    fail = lambda entry, err: (f"SELECT mark_failed({entry}, $e${err}$e$, {MAX_ATTEMPTS}, '{BASE}');\n"
                               "COMMIT;\n\\q")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if relay_once('SELECT ledger_id FROM claim_ready(1);', fail) is None:
            pending = int(sql("SELECT count(*) FROM outbox WHERE sent_at IS NULL AND parked_at IS NULL;"))
            if not pending:
                break
            time.sleep(.1)  # a row is backing off; wait for it to come due
    order_seen = [e for e, _ in LOG]
    first_fail = order_seen.index(bad)
    good_done = max(order_seen.index(g) for g in good_ids)
    attempts, parked, err = sql(f"SELECT attempts, parked_at IS NOT NULL, last_error FROM outbox "
                                f"WHERE ledger_id={bad};").split('|')
    fails = [o for e, o in LOG if e == bad]
    assert (int(attempts), parked, emails(good), len(fails)) == (MAX_ATTEMPTS, 't', 3, MAX_ATTEMPTS)
    assert first_fail < good_done < len(order_seen) - 1  # good rows finished while bad was still retrying
    report(f'PASS backoff + park: row {bad} failed {len(fails)} times and was parked (last_error={err}); '
           f'rows {good_ids} were emailed while it was backing off; emails={emails(good)}')
    report('RELAY ORDER ' + ' '.join(f'{e}:{"ok" if o in ("emailed", "duplicate_message") else "500"}'
                                     for e, o in LOG))
    LOG.clear()


def replay(bad_order, bad):
    POISON.discard(bad_order)  # the template is fixed
    assert sql(f"SELECT replay_parked({bad});") == 't'
    while relay_once('SELECT ledger_id FROM claim_ready(1);', lambda e, err: 'ROLLBACK;\n\\q') is not None:
        pass
    sent = sql(f"SELECT sent_at IS NOT NULL FROM outbox WHERE ledger_id={bad};")
    assert sent == 't' and emails([bad_order]) == 1
    report(f'PASS replay after the fix: row {bad} sent, emails={emails([bad_order])}')


def purge():
    n = 2000
    sql(f"""INSERT INTO account(id,currency) SELECT 'a_bulk_'||g,'usd' FROM generate_series(1,{n}) g;
            INSERT INTO checkout_payment SELECT 'o_bulk_'||g,'pi_bulk_'||g,'a_bulk_'||g,2500
              FROM generate_series(1,{n}) g;
            SELECT count(*) FROM (SELECT record_success('evt_bulk_'||g,'pi_bulk_'||g,2500,'usd')
              FROM generate_series(1,{n}) g) s;
            UPDATE outbox SET sent_at = now() - interval '8 days'
             WHERE ledger_id IN (SELECT id FROM ledger WHERE order_id LIKE 'o_bulk_%');""")
    before = sql("SELECT (SELECT count(*) FROM outbox), (SELECT count(*) FROM ledger);").split('|')
    batches, deleted = 0, 0
    while True:
        got = int(sql("SELECT purge_sent(interval '7 days', 500);"))
        if not got:
            break
        batches, deleted = batches + 1, deleted + got
    after = sql("SELECT (SELECT count(*) FROM outbox), (SELECT count(*) FROM ledger);").split('|')
    assert deleted == n and int(after[0]) == int(before[0]) - n and after[1] == before[1]
    report(f'PASS purge sent rows older than 7 days: deleted={deleted} in {batches} batches of 500; '
           f'outbox {before[0]} -> {after[0]} (recent rows kept); ledger {before[1]} -> {after[1]} (untouched)')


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
        report('PostgreSQL ' + sql('SHOW server_version;') + ' | isolated disposable Docker container | '
               f'max_attempts={MAX_ATTEMPTS} base_delay={BASE}')
        for f in ('webhook.sql', 'relay.sql'):
            sql((HERE / f).read_text(encoding='utf-8'))
        sql('CREATE EXTENSION pgrowlocks;')
        sql('CREATE DATABASE receipts;')
        sql((HERE / 'receipts.sql').read_text(encoding='utf-8'), db='receipts')
        with HTTPServer(('127.0.0.1', 0), ReceiptService) as service:
            PORT = service.server_port
            thread = threading.Thread(target=service.serve_forever, daemon=True)
            thread.start()
            try:
                bad_order, good = 'o_poison', ['o_ok_1', 'o_ok_2', 'o_ok_3']
                POISON.add(bad_order)
                bad = pay(bad_order)  # oldest row, front of the queue
                good_ids = [pay(o) for o in good]
                stuck_queue(bad, good)
                sql((HERE / 'poison.sql').read_text(encoding='utf-8'))
                park_and_move_on(bad, good, good_ids)
                replay(bad_order, bad)
                purge()
            finally:
                service.shutdown()
                thread.join(10)
    finally:
        docker('rm', '--force', '--volumes', CONTAINER)
        report('CLEANUP disposable container removed')
    (HERE / 'test-output.txt').write_text('\n'.join(REPORT) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
