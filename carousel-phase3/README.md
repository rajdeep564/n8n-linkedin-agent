# Payment Journal, part 3: poison rows, parking and cleanup

Part 2 (`../carousel-phase2`) sends outbox rows with `FOR UPDATE SKIP LOCKED`. Its relay always takes the
oldest unsent row, so one row that can never succeed blocks every row behind it. This part fixes that.

| File | What it is |
| --- | --- |
| `sql/webhook.sql`, `sql/relay.sql`, `sql/receipts.sql` | Parts 1 and 2, unchanged |
| `sql/poison.sql` | `attempts`, `next_try_at`, `parked_at`, `last_error`; `claim_ready()`, `mark_failed()` with doubling backoff and parking, `replay_parked()`, and `purge_sent()` for batched cleanup |
| `sql/poison_test.py` | Disposable Postgres 16 in Docker (`--network none`, tmpfs). A receipt service that always fails for one order, the part 2 relay (stuck), the part 3 relay (parks it), a replay, and a purge of 2,000 old sent rows |
| `sql/test-output.txt` | The last run |
| `output/` | Rendered slides and `poison-rows.pdf` |

Run it (needs Docker and Python 3):

```powershell
cd sql; python poison_test.py
```

The test uses a 100 ms base delay so it finishes quickly. In production you'd use something like 30 seconds.
The deck spec lives in `weekly-linkedin-agent/decks/queue/payment-journal-poison/` and passes the critic.
