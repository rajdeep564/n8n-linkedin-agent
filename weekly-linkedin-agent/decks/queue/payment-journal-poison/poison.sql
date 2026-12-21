-- Part 3 of the Payment Journal. Loads after webhook.sql and relay.sql.
-- One row that always fails must not hold up the rows behind it.
-- Failures back off, and after p_max attempts the row is parked for a human.
ALTER TABLE outbox
    ADD COLUMN attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN next_try_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN parked_at timestamptz,
    ADD COLUMN last_error text;
DROP INDEX outbox_unsent;
CREATE INDEX outbox_ready ON outbox (next_try_at)
    WHERE sent_at IS NULL AND parked_at IS NULL;

-- Claim only rows that are due. A row backing off is not claimed again until next_try_at.
CREATE FUNCTION claim_ready(p_limit int)
RETURNS SETOF outbox LANGUAGE sql AS $$
    SELECT * FROM outbox
     WHERE sent_at IS NULL AND parked_at IS NULL
       AND next_try_at <= now()
     ORDER BY next_try_at, ledger_id
     LIMIT p_limit
       FOR UPDATE SKIP LOCKED;
$$;

-- Called in the claiming transaction when delivery fails. Right-hand values are the old ones.
CREATE FUNCTION mark_failed(p_id bigint, p_error text, p_max int, p_base interval)
RETURNS text LANGUAGE sql AS $$
UPDATE outbox
   SET attempts = attempts + 1,
       last_error = p_error,
       next_try_at = now()
           + p_base * 2 ^ attempts,
       parked_at = CASE
           WHEN attempts + 1 >= p_max
           THEN now() END
 WHERE ledger_id = p_id
RETURNING CASE WHEN parked_at IS NULL THEN 'retry_later' ELSE 'parked' END;
$$;

-- After the cause is fixed: put a parked row back in line. It still sends one email,
-- because the receipt service dedupes on ledger_id.
CREATE FUNCTION replay_parked(p_id bigint)
RETURNS boolean LANGUAGE sql AS $$
    UPDATE outbox
       SET parked_at = NULL, attempts = 0, next_try_at = now(), last_error = NULL
     WHERE ledger_id = p_id AND parked_at IS NOT NULL
    RETURNING true;
$$;

-- Cleanup: delete old sent rows in small batches. Parked and unsent rows stay.
-- The ledger is the audit trail and is never touched here.
CREATE FUNCTION purge_sent(p_older_than interval, p_batch int)
RETURNS integer LANGUAGE sql AS $$
    WITH doomed AS (
        SELECT ledger_id FROM outbox
         WHERE sent_at < now() - p_older_than
         ORDER BY ledger_id
         LIMIT p_batch
           FOR UPDATE SKIP LOCKED),
    gone AS (
        DELETE FROM outbox o USING doomed d
         WHERE o.ledger_id = d.ledger_id
        RETURNING 1)
    SELECT count(*)::int FROM gone;
$$;
