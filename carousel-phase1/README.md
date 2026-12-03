# Stripe webhook carousel · Payment Journal

The selected C design is one LinkedIn document post. [Open the eight-page PDF](output/payment-journal.pdf), [read the caption](editorial/CAPTION.txt), or [view all eight pages together](output/contact-sheet.png). The full-size PNGs next to the PDF were rasterized from the actual export. The [slide-by-slide evidence map](editorial/sources.md) ties the copy to official documentation and the database fixture.

The [handwritten final storyboard](payment-journal.json) drives the folios. Run `payment_journal.py` with Python 3, then `qa\export-final.cmd` on Windows to validate the layout and export. The SQL fragment on folio 5 is checked against the executable fixture when the pages are generated.

## Original direction proofs

Choose a visual direction using the cover and mechanism slide together. Open a single-slide PNG at native size to assess phone readability.

| Direction | Cover | Slide 4 | Pair |
| --- | --- | --- | --- |
| A · Systems fieldnotes | [PNG](previews/a1.png) | [PNG](previews/a4.png) | [Compare](previews/a-pair.png) |
| B · Terminal trace | [PNG](previews/b1.png) | [PNG](previews/b4.png) | [Compare](previews/b-pair.png) |
| C · Payment journal | [PNG](previews/c1.png) | [PNG](previews/c4.png) | [Compare](previews/c-pair.png) |

The [handwritten mechanism spec](preview-spec.json) identifies actors, message order, failure, replay and evidence. The sequence renderer assigns each actor a fixed horizontal lane and each message its own vertical slot. A cross and dashed line mark the missing acknowledgement. Only redelivery receives the highlighted arrow on slide 4. The specimen IDs use the same ink and paper across all variants. Each provider claim has an [official-source evidence card](evidence/claims.md).

## Edge measurements

Run `qa\render-windows.cmd` from Windows. It uses the installed Edge and bundled Playwright, Node and Python runtimes. The offline browser loads the included font files, waits for `document.fonts.ready` and two animation frames, then measures the rendered document. HTML text uses per-line DOM Range rectangles. SVG text uses its bounding box transformed to viewport pixels with its screen CTM. The checker compares text rectangles against one another, clipping ancestors and the 1080 × 1350 canvas. It measures effective font size and samples message routes at approximately two-pixel intervals to detect a line crossing text. It enforces the prose and code budgets before exporting each PNG. The remaining decorative geometry is visually reviewed.

The [failing control](qa/broken.png) deliberately uses 18 px type, overlapping labels, a clipping ancestor and off-canvas text. The suite requires all four findings and six passing real slides. See the [machine-readable results](qa/edge-report.json).

## Transaction fixture

Run `sql\run-windows.cmd` with Docker running. The harness starts a temporary network-isolated PostgreSQL 16 container on a memory-backed data directory, uses separate database sessions and removes its container. No database port is published. The race tests inspect `pg_blocking_pids` before releasing the winning transaction. The crash test terminates the actual backend before commit. The HTTP fixture closes a real client connection after commit and before returning the first status.

The [SQL](sql/webhook.sql) uses the transport event ID as an inbox key and `UNIQUE (order_id, effect_kind)` for the one business credit. The winning insert gates the ledger, balance movement and outbox work in one transaction. The [observed counts](sql/test-output.txt) use 2,500 USD minor units. This fixture begins with the verified-event boundary, exercises local settlement effects and ends at the committed outbox. The Stripe API, checkout retry, signature verification and downstream delivery are outside the executed test.
