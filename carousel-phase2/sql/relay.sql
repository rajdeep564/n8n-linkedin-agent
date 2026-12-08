-- Part 2 of the Payment Journal. Loads after webhook.sql, in the same database.
-- record_success() already writes one outbox row in the payment's own transaction.
-- A relay process turns each unsent row into one receipt request.
ALTER TABLE outbox ADD COLUMN sent_at timestamptz;
CREATE INDEX outbox_unsent ON outbox (ledger_id) WHERE sent_at IS NULL;

-- Step 1, inside BEGIN: lock a batch of unsent rows. Rows another relay holds are skipped.
CREATE FUNCTION claim_receipts(p_limit int)
RETURNS SETOF outbox LANGUAGE sql AS $$
    SELECT * FROM outbox
     WHERE sent_at IS NULL
     ORDER BY ledger_id
     LIMIT p_limit
       FOR UPDATE SKIP LOCKED;
$$;

-- Step 2: POST each payload to the receipt service with Idempotency-Key = ledger_id.
-- Step 3, same transaction: mark what was delivered, then COMMIT.
-- A crash before COMMIT rolls the mark back, so the row is claimed and sent again.
CREATE FUNCTION mark_sent(p_ids bigint[])
RETURNS integer LANGUAGE sql AS $$
    WITH done AS (
        UPDATE outbox SET sent_at = now()
         WHERE ledger_id = ANY(p_ids) AND sent_at IS NULL
        RETURNING 1)
    SELECT count(*)::int FROM done;
$$;
