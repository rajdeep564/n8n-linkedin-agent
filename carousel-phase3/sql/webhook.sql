-- Scope: one Stripe account, one mode, one full settlement per local order.
-- The receiver first verifies Stripe's signature and selects payment_intent.succeeded.
-- This procedure records money already paid. It never initiates a Stripe payment.
CREATE TABLE account (
    id text PRIMARY KEY,
    currency text NOT NULL,
    balance_minor bigint NOT NULL DEFAULT 0
);
CREATE TABLE checkout_payment (
    order_id text PRIMARY KEY,
    intent_id text NOT NULL UNIQUE,
    account_id text NOT NULL REFERENCES account(id),
    expected_minor bigint NOT NULL CHECK (expected_minor > 0)
);
CREATE TABLE inbox (
    event_id text PRIMARY KEY,
    order_id text NOT NULL REFERENCES checkout_payment(order_id)
);
CREATE TABLE ledger (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id text NOT NULL REFERENCES checkout_payment(order_id),
    effect_kind text NOT NULL CHECK (effect_kind = 'record_full_payment'),
    amount_minor bigint NOT NULL CHECK (amount_minor > 0),
    UNIQUE (order_id, effect_kind)
);
CREATE TABLE outbox (
    ledger_id bigint PRIMARY KEY REFERENCES ledger(id),
    payload jsonb NOT NULL
);

CREATE FUNCTION record_success(
    p_event text,
    p_intent text,
    p_received_minor bigint,
    p_currency text
) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    payment checkout_payment%ROWTYPE;
    entry_id bigint;
BEGIN
    SELECT * INTO STRICT payment FROM checkout_payment WHERE intent_id = p_intent;
    IF p_received_minor IS DISTINCT FROM payment.expected_minor
       OR p_currency IS DISTINCT FROM (SELECT currency FROM account WHERE id = payment.account_id)
    THEN
        RAISE EXCEPTION 'Unexpected amount or currency for order %', payment.order_id;
    END IF;

    INSERT INTO inbox (event_id, order_id) VALUES (p_event, payment.order_id)
    ON CONFLICT (event_id) DO NOTHING;
    IF NOT FOUND THEN
        IF NOT EXISTS (SELECT 1 FROM inbox WHERE event_id = p_event AND order_id = payment.order_id) THEN
            RAISE EXCEPTION 'Event identity conflict';
        END IF;
        RETURN 'duplicate_event';
    END IF;

    INSERT INTO ledger (order_id, effect_kind, amount_minor)
    VALUES (payment.order_id, 'record_full_payment', payment.expected_minor)
    ON CONFLICT (order_id, effect_kind) DO NOTHING
    RETURNING id INTO entry_id;
    IF NOT FOUND THEN
        RETURN 'duplicate_effect';
    END IF;

    UPDATE account SET balance_minor = balance_minor + payment.expected_minor
     WHERE id = payment.account_id;
    INSERT INTO outbox (ledger_id, payload)
    VALUES (entry_id, jsonb_build_object('order_id',payment.order_id,
                                        'intent_id',p_intent,
                                        'amount_minor',payment.expected_minor));
    RETURN 'applied';
END;
$$;
-- Application: BEGIN; SELECT record_success(...); COMMIT; then acknowledge with 2xx.
