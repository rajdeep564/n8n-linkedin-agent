# Payment Journal, part 2: the outbox relay

Part 1 (`../carousel-phase1`) writes one outbox row in the same transaction as the payment.
This part sends each row as one receipt email, even when processes die at the worst moment.

| File | What it is |
| --- | --- |
| `sql/webhook.sql` | Part 1 schema, unchanged |
| `sql/relay.sql` | `claim_receipts()` with `FOR UPDATE SKIP LOCKED`, and `mark_sent()` |
| `sql/receipts.sql` | The receipt service's own database: dedupes on message ID before emailing |
| `sql/relay_test.py` | Disposable Postgres 16 in Docker (`--network none`, tmpfs). Kills the handler and relays with `pg_terminate_backend`, and reads row locks with `pgrowlocks` |
| `sql/test-output.txt` | The last run |
| `output/` | Rendered slides and `outbox-relay.pdf` |

Run it (needs Docker and Python 3):

```powershell
cd sql; python relay_test.py
```

The deck spec lives in `weekly-linkedin-agent/decks/queue/payment-journal-outbox/` and passes the critic.
