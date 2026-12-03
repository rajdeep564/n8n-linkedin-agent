# Payment Journal · editorial proof

This is one educational LinkedIn document post. The example checkout and short IDs are illustrative. The receiver results come from an isolated PostgreSQL test using 2,500 USD minor units. The test begins after the verified-event boundary.

## Slide claims

The [evidence ledger](../evidence/claims.md) provides the dated claim, exact quote and official URL for each S or P reference. Implementation decisions and observed counts point directly to the executable fixture.

| Slide | Claim to check | Evidence |
| --- | --- | --- |
| 1 · Missing receipt | A payment can succeed while the checkout client is waiting on a response it never receives. The example uses a single PaymentIntent. | S1 and S3. The missing response is a scenario. [Stripe network errors](https://docs.stripe.com/error-low-level#network-errors) |
| 2 · Identities | Checkout associates a purchase with its PaymentIntent. A later success event reports that payment. The receiver uses the event ID to recognize a replay and a separate purchase/effect key to guard its local credit. | S1, S2, S5. The two local keys are fixture decisions. [PaymentIntents](https://docs.stripe.com/api/payment_intents) · [Fixture schema](../sql/webhook.sql) |
| 3 · Uncertain checkout | Resume with the known intent. For an ambiguous API v1 create, retry the original request with identical parameters and key within the first 24 hours. Reconcile an unresolved outcome beyond the window. A new key can start a second operation. If another PaymentIntent is created and successfully confirmed after the original payment succeeded, the customer can be charged again. | S1–S4. The warning describes a possible outcome. [Stripe network errors](https://docs.stripe.com/error-low-level#network-errors) · [Idempotent requests](https://docs.stripe.com/api/idempotent_requests) |
| 4 · Commit then replay | The example handler wraps `record_success()` in a transaction and commits before acknowledging. After a lost response, the fixture redelivers the same event. The handler recognizes its event ID, returns HTTP 204 and leaves the balance unchanged. | S5–S8, P1–P2, fixture. [Duplicate event guidance](https://docs.stripe.com/webhooks#handle-duplicate-events) · [Lost-response output](../sql/test-output.txt) · [Test harness](../sql/replay_test.py) |
| 5 · Conditional write | The ledger INSERT uses `ON CONFLICT (order_id, effect_kind) DO NOTHING`. A successful insert supplies the ledger row’s ID. Only that path updates the balance and creates the outbox row in the same transaction. | P1–P2. [SQL function](../sql/webhook.sql) |
| 6 · Two event IDs | Distinct Event objects can describe the same occurrence. The concurrent test recorded both event IDs. It ended with one ledger entry, a balance increase of 2,500 USD minor units, and one outbox row. | S5, P2. [Duplicate event guidance](https://docs.stripe.com/webhooks#handle-duplicate-events) · [Distinct-events test](../sql/test-output.txt) |
| 7 · Key scope | The fixture assumes one full-payment credit per order. Per-capture accounting needs capture-level identity, individual refunds need separate reversal identities, and a repeat purchase needs its own order. | S2, S9, S10. These accounting keys are design choices. [Stripe multicapture](https://docs.stripe.com/payments/multicapture) · [Refunds](https://docs.stripe.com/api/refunds/create) |
| 8 · Failure tests | Terminating an open transaction rolled back every write. Redelivery applied the credit. Closing the HTTP connection after a committed credit then replaying returned 204 with the balance and outbox counts intact. The closing line is an editorial takeaway; the question stays in the caption. | P1, P3. [Test harness](../sql/replay_test.py) · [Observed output](../sql/test-output.txt) |

## Caption claims

The caption opens with the cover's checkout scenario (illustrative, S1–S4). The $25 credit followed by a lost HTTP response comes from the lost-acknowledgement fixture, re-run on 3 December 2026 with all six cases passing. The two distinct event IDs come from a separate concurrent replay case. The transaction and conditional balance/outbox writes are defined in the SQL above. The caption makes no claim about a live Stripe charge, an employer system or external outbox delivery.

## Optional personal input

The caption leaves `[MY TAKE]` open for your answer to question 2. The other prompts are alternatives if you prefer a different angle.

1. Which identifier would you put first in the on-call log when checkout times out, and which record would it help you find?
2. If two different events describe one settled order, which database row would you inspect first to check whether the balance actually moved twice?
3. If the original create request is still unresolved beyond the retry window, what evidence would you want before allowing another payment attempt?
