# Webhook retries · evidence ledger

Provider: **Stripe**, using API v1 PaymentIntents and snapshot webhook events. The order, customer, amount, IDs and network failures in the carousel are illustrative. The example makes no claim about Rajdeep's employment or past implementation.

Official pages checked on **3 December 2026**. This is a retrieval date. The cited sections give no dependable article publication date.

## Stripe behavior

| ID | Claim supported by the source | Exact supporting excerpt | Official source |
| --- | --- | --- | --- |
| S1 | One PaymentIntent can produce at most one successful charge. A success event reports a payment that has already succeeded. | “creates at most one successful charge.” The entry for `payment_intent.succeeded` says “Occurs when a PaymentIntent has successfully completed payment.” | [PaymentIntents API](https://docs.stripe.com/api/payment_intents) |
| S2 | Stripe recommends a PaymentIntent for each order or customer session. An interrupted checkout can resume against its original intent. | “exactly one PaymentIntent for each order or customer session” and “attempt to reuse the same PaymentIntent instead of creating a new one.” | [PaymentIntents API](https://docs.stripe.com/api/payment_intents) · [PaymentIntent best practices](https://docs.stripe.com/payments/payment-intents#best-practices) |
| S3 | When a create request has an uncertain outcome, retry the same request with its original key and parameters within 24 hours. | “Retry with the same idempotency key and parameters within the first 24 hours after the original request.” | [Network errors](https://docs.stripe.com/error-low-level#network-errors) |
| S4 | Stripe may prune a v1 key once it is at least 24 hours old. Reuse after pruning can start a new request. Reconcile an unresolved outcome before initiating another operation. | “after they’re at least 24 hours old. We generate a new request if a key is reused after the original is pruned.” Also “stop retrying and reconcile the outcome”. | [Idempotent requests](https://docs.stripe.com/api/idempotent_requests) · [Network errors](https://docs.stripe.com/error-low-level#network-errors) |
| S5 | A webhook receiver may see the same event again. Distinct Event objects can also describe the same occurrence. Stripe points to the affected object ID and event type when identifying that case. | “the same event more than once” · “two separate Event objects” · “the ID of the object in `data.object` along with the `event.type`” | [Duplicate webhook events](https://docs.stripe.com/webhooks#handle-duplicate-events) |
| S6 | Failed live deliveries are retried for up to three days with backoff. A timeout can leave a committed receiver eligible for redelivery. | “Stripe attempts to deliver events to your destination for up to three days with an exponential back off in live mode.” The delivery error table describes a timeout as “too long to respond”. | [Automatic retries](https://docs.stripe.com/events/how-events-work#automatic-retries) · [Delivery failure diagnostics](https://docs.stripe.com/events/manage-webhook-endpoints) |
| S7 | Signature verification must use the original request body. | “the exact UTF-8 string Stripe sent, without any modifications.” | [Check the request body](https://docs.stripe.com/events/manage-webhook-endpoints#check-the-request-body) |
| S8 | Respond promptly with a success status. Keep lengthy downstream processing outside the request. | “quickly return a successful status code (`2xx`) before any complex logic” | [Return a 2xx response](https://docs.stripe.com/events/manage-webhook-endpoints#quickly-return-a-2xx-response) |
| S9 | In eligible multicapture flows, one PaymentIntent can have multiple captures. | “Capture a PaymentIntent multiple times, up to the authorized amount.” | [Multicapture](https://docs.stripe.com/payments/multicapture) |
| S10 | Several partial refunds can apply to one original charge. | “You can optionally refund only part of a charge. You can do so multiple times, until the entire charge has been refunded.” | [Create a refund](https://docs.stripe.com/api/refunds/create) |

## PostgreSQL behavior

| ID | Claim supported by the source | Exact supporting excerpt | Official source |
| --- | --- | --- | --- |
| P1 | Ledger insertion, balance adjustment and outbox insertion can share one atomic transaction. | “it bundles multiple steps into a single, all-or-nothing operation.” | [PostgreSQL 16 · transactions](https://www.postgresql.org/docs/16/tutorial-transactions.html) |
| P2 | A uniqueness conflict can skip insertion. A skipped row produces no result from `INSERT … RETURNING`. That result can gate the balance adjustment and outbox write. | “`ON CONFLICT DO NOTHING` simply avoids inserting a row” and “Only rows that were successfully inserted or updated will be returned.” | [PostgreSQL 16 · INSERT](https://www.postgresql.org/docs/16/sql-insert.html) |
| P3 | Terminating the database session while its explicit transaction is still open rolls the transaction back. | “For either normal or abnormal termination, any open transaction is rolled back” | [PostgreSQL 16 · protocol termination](https://www.postgresql.org/docs/16/protocol-flow.html#PROTOCOL-FLOW-TERMINATION) |

## How to read the diagrams and tests

**Checkout boundary.** The proposed application allocates one logical payment identity per purchase and one persistent key per Stripe operation. An event ID first arrives on the notification side. The checkout mapping and v1 retry policy therefore protect a different boundary from the ledger constraint. The lost checkout response on the cover is an example consistent with S1–S4.

**Webhook boundary.** In this example, the verified success handler records a local effect. Its design places the ledger entry, local balance movement and outbox row in one short transaction. The caller sends the acknowledgement after commit. Dropping that acknowledgement and delivering again is the test's simulated failure, supported by S5–S8 and P1–P3. The SQL harness tests local state transitions; it cannot observe a Stripe account, an actual remote charge, an issued signature, Stripe's retry timing or delivery by a downstream outbox consumer.

**Key assumption.** The fixture handles one Stripe account and mode. Each order maps to one unique PaymentIntent and earns one full-payment credit in one account and currency. The inbox uses the event ID. The ledger uses `UNIQUE (order_id, effect_kind)` with `effect_kind = 'record_full_payment'`. The first ledger insert supplies the ID for one outbox row and gates the balance increment. [Executable schema and function](../sql/webhook.sql)

The one-time full-payment key has these boundaries:

- Multiple captures can require multiple balance movements. For capture-level accounting, identify each capture movement separately (S9).
- Each partial refund can require its own reversal. Identify the refund and record its signed effect separately (S10).
- A returning customer buying the same item again creates a new purchase. Assign that purchase its own payment identity. A key derived solely from customer and product would suppress a legitimate second purchase (design inference from S2).

**Delivery scope.** A committed outbox row proves the work was recorded locally. A later consumer that calls another system needs its own replay handling. End-to-end exactly-once external delivery is outside this fixture.
