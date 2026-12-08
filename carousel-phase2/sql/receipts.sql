-- The receipt service, in its own database. The relay may deliver a message
-- more than once, so the service records each message ID before emailing.
CREATE TABLE receipt_inbox (
    message_id bigint PRIMARY KEY,
    order_id text NOT NULL
);
CREATE TABLE email_log (
    message_id bigint PRIMARY KEY REFERENCES receipt_inbox(message_id),
    order_id text NOT NULL
);

CREATE FUNCTION accept_receipt(p_message bigint, p_order text)
RETURNS text LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO receipt_inbox (message_id, order_id)
    VALUES (p_message, p_order)
    ON CONFLICT (message_id) DO NOTHING;
    IF NOT FOUND THEN
        RETURN 'duplicate_message';
    END IF;
    INSERT INTO email_log (message_id, order_id) VALUES (p_message, p_order);
    RETURN 'emailed';
END;
$$;
