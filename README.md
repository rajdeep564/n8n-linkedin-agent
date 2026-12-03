# n8n LinkedIn agent

A weekly LinkedIn carousel pipeline that runs entirely on one laptop and is allowed to say no.

Every Monday, n8n triggers a local Python service. It picks a topic, has a local LLM draft a carousel as structured JSON, checks the draft against 19 rules, renders and measures every slide in a real browser, and puts the result in a review dashboard. Nothing is published automatically: a person approves and posts.

The repo also contains **Payment Journal**, the reference carousel the pipeline was built around. It covers webhook idempotency with Stripe and PostgreSQL, and comes with an executable SQL fixture and a replay test.

---

## Contents

1. [System architecture](#1-system-architecture)
2. [The weekly run](#2-the-weekly-run)
3. [Topic selection](#3-topic-selection)
4. [LLM drafting with a critic loop](#4-llm-drafting-with-a-critic-loop)
5. [DeckSpec: slides as data](#5-deckspec-slides-as-data)
6. [The critic: 19 rules](#6-the-critic-19-rules)
7. [Rendering and layout measurement](#7-rendering-and-layout-measurement)
8. [Repetition control](#8-repetition-control)
9. [Human review and the post lifecycle](#9-human-review-and-the-post-lifecycle)
10. [Local service security](#10-local-service-security)
11. [Reliability: idempotent, crash-safe runs](#11-reliability-idempotent-crash-safe-runs)
12. [Testing](#12-testing)
13. [Case study: Payment Journal and webhook idempotency](#13-case-study-payment-journal-and-webhook-idempotency)
14. [Repository layout](#14-repository-layout)
15. [Running it](#15-running-it)

---

## 1. System architecture

Everything runs locally. n8n runs in Docker. The helper, Ollama and Edge run on the Windows host. The only network calls go to the GitHub Releases API, to discover topics.

```mermaid
flowchart TB
    subgraph Docker["Docker"]
        N8N["n8n<br/>Schedule Trigger<br/>+ HTTP Request"]
    end

    subgraph Host["Windows host (loopback only)"]
        direction TB
        API["Helper service<br/>Python http.server<br/>127.0.0.1:18787"]
        PICK["Topic picker<br/>content.py"]
        LLM["Ollama<br/>qwen2.5-coder 7B"]
        CRITIC["Critic<br/>deck/rules.py"]
        DRAW["SVG renderer<br/>deck/draw.py"]
        EDGE["Edge + Playwright<br/>measure + export"]
        DB[("SQLite<br/>history.sqlite")]
        FS[("drafts/ folder<br/>PNG, PDF, spec")]
        UI["Review dashboard<br/>localhost:18787"]
    end

    GH["GitHub Releases API"]
    YOU(["You"])
    LI(["LinkedIn"])

    N8N -- "POST /plan<br/>Bearer token" --> API
    API --> PICK
    PICK -- "fresh releases" --> GH
    PICK --> LLM
    LLM <-- "repair loop" --> CRITIC
    CRITIC --> DRAW --> EDGE --> FS
    API <--> DB
    UI --> FS
    UI <--> DB
    YOU --> UI
    YOU -- "manual upload" --> LI
```

| Component | Technology | Why |
| --- | --- | --- |
| Scheduler | n8n Schedule Trigger + HTTP Request node | Visual, restartable, keeps execution history; the timezone is set per workflow (Asia/Kolkata). |
| Orchestration | Python standard library `http.server` | No dependencies. One process serves both the n8n webhook and the dashboard. |
| Drafting | Ollama with a local 7B model | Free, private, no API key. Its weakness is handled by the critic, not hidden. |
| Rendering | Hand-built SVG inside HTML | Exact control of geometry, so layout rules can be enforced. |
| Measurement and export | Microsoft Edge driven by Playwright, PDF assembled with pdf-lib | Measures the text as it actually renders, not as estimated. |
| State | SQLite | One file and transactional; enough for a weekly job. |

---

## 2. The weekly run

```mermaid
sequenceDiagram
    autonumber
    participant N as n8n (Docker)
    participant H as Helper :18787
    participant DB as SQLite
    participant T as Topic picker
    participant O as Ollama
    participant C as Critic
    participant E as Edge / Playwright
    participant F as drafts/

    N->>H: POST /plan (Authorization: Bearer ...)
    H->>DB: Is this ISO week already generated?
    alt already generated
        DB-->>H: yes
        H-->>N: 200 {created: false}
    else new week
        H->>DB: Load the last 8 decks (history)
        H->>T: make_plan(monday, now, history)
        T->>O: Draft a DeckSpec (JSON mode)
        loop up to 3 attempts
            O-->>T: DeckSpec JSON
            T->>C: critique(spec, history)
            C-->>T: findings with reasons
            T->>O: Fix these findings (if any)
        end
        H->>E: Render slides, measure, export
        E-->>F: slide-NN.png, carousel.pdf, layout-report.json
        H->>DB: Insert post (draft or needs_review), deck, week
        H-->>N: 200 {created: true, status, findings}
    end
```

**How it's implemented:** `server.generate()` holds a process lock and a SQLite transaction for the whole run, writes everything into a staging folder, and moves it into place with one atomic rename (see [section 11](#11-reliability-idempotent-crash-safe-runs)).

---

## 3. Topic selection

```mermaid
flowchart TD
    A["Monday run"] --> B{"Spec waiting in<br/>decks/queue/?"}
    B -- yes --> Q["Use the authored spec<br/>(highest quality)"]
    B -- no --> C{"Fresh stable release<br/>in the last 7 days?"}
    C -- yes --> R["Topic: what changed and<br/>how to test it before upgrading"]
    C -- no --> P["Topic: a portfolio subject<br/>not used in the last 6 decks"]
    R --> D["LLM drafts a DeckSpec"]
    P --> D
    Q --> K["Critic"]
    D --> K
```

**Concepts and implementation**

- **Authored-first queue.** The best decks are written deliberately, by a person or a stronger model. `content.queued()` takes the first folder in `decks/queue/` whose deck id hasn't been used. After a clean build, the folder moves to `decks/used/`.
- **Freshness scoring.** `content.releases()` reads the GitHub Releases API for a weighted list of repositories in parallel (a `ThreadPoolExecutor`). It skips drafts and pre-releases and scores each release as `repo_weight × 2 + (7 − age_in_days)`.
- **Evidence capture.** The chosen release's notes are cleaned (images, comments and link targets removed) and stored as an evidence record: URL, claim, excerpt and retrieval date.
- **Fallback.** With no fresh release, the topic rotates through `profile.json → public_topics`, skipping recent topics. The dashboard warns that official sources still need adding.

---

## 4. LLM drafting with a critic loop

The model is treated as an unreliable author in a **generator → critic → repair** loop. Prompting alone doesn't make the output trustworthy; the critic does.

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Parse: model returns text
    Parse --> Critique: valid JSON object
    Parse --> Repair: invalid JSON
    Critique --> Accepted: 0 findings
    Critique --> Repair: findings and attempts < 3
    Critique --> NeedsReview: findings and attempts = 3
    Repair --> Draft: findings sent back as a numbered list
    Accepted --> [*]
    NeedsReview --> [*]
```

**Concepts and implementation (`content.draft_deck`)**

- **Structured output.** Ollama runs in `format: "json"` mode, at temperature 0.4 with a 16k context window.
- **Schema in the prompt, plus one example.** The system prompt lists each layout's fields and limits, followed by one valid DeckSpec on a different topic. The prompt says not to copy its wording.
- **Evidence is data, not instructions.** The prompt says so explicitly. After parsing, the code **overwrites** `spec.evidence` with the evidence it gathered itself. The model can cite sources but never define them. This blocks invented sources and prompt injection hidden in release notes.
- **Actionable feedback.** Each finding includes the rule, the slide and a concrete fix ("Heading line 'n8n stable update' is 17 characters; keep it under 15."). The model sees its previous answer and the numbered findings, and must return the whole corrected JSON.
- **Bounded cost.** At most 1 draft plus 2 repairs. In practice this took about two minutes on a laptop with no GPU.
- **Honest failure.** If findings remain, the post is saved as `needs_review` with its findings attached. It's never silently accepted.

---

## 5. DeckSpec: slides as data

A deck is a declarative JSON document. The renderer owns all geometry and colour; the author (person or model) chooses only content and meaning.

```mermaid
classDiagram
    class DeckSpec {
        id
        title
        series
        topic
        spine
        evidence
        claims
        spec_updated
        slides[]
        caption
    }
    class Spine {
        incident
        hook_terms[]
        cta_question
        my_take_prompt
    }
    class Slide {
        layout
        heading[]
        lead[]
        evidence[]
        takeaway[]
    }
    class Message {
        from
        to
        label
        status
    }
    DeckSpec *-- Spine
    DeckSpec *-- "5..10" Slide
    Slide <|-- Cover
    Slide <|-- Links
    Slide <|-- Decision
    Slide <|-- Sequence
    Slide <|-- Code
    Slide <|-- FanIn
    Slide <|-- Rows
    Slide <|-- Checklist
    Sequence *-- "3..8" Message
```

**Concepts and implementation**

- **Story spine.** One `incident` drives both the cover and the caption's first line. `hook_terms` lets the critic check that they match.
- **Semantic status instead of colour.** Arrows declare `ok`, `info`, `retry`, `success` or `fail`. `draw.STATUS_INK` maps status to colour: failures are terracotta and dashed with a ✕, success is green, retries are thick navy. A model can't draw a failure in green, because it never picks colours.
- **Eight layouts.** `cover`, `links`, `decision`, `sequence`, `code`, `fanin`, `rows`, `checklist`. Each is a function in `deck/draw.py` that places elements on a fixed 1080×1350 grid. For example, sequence diagrams use three fixed lanes at x = 205, 540 and 882, with one message every 66px.
- **Claims with timestamps.** Measured results (for example, from the SQL replay test) are stored with `source` and `run_at`, so stale numbers can be detected.

---

## 6. The critic: 19 rules

`deck/rules.critique(spec, history, root)` returns a list of findings: `{check, slide, route, reason}`. `route` says who should fix it: `architect` (structure) or `writer` (words). An empty list means the deck may be rendered.

Every rule exists because a real draft broke it.

```mermaid
mindmap
  root((Critic))
    Structure
      5 to 10 slides
      cover first
      known layouts
      every slide cites evidence
    Diagrams
      failure drawn as fail
      no colour fields
      sequence must close
      decision has one chosen branch
      risk shown as warning
    Code
      starts at a full statement
      key line on exactly one line
      exact excerpt of a source
    Words
      character budgets per line
      word budget per slide
      no question on last slide
    Caption
      hook matches cover
      one question only
      MY TAKE slot present
      name the items, not a count
      topic hashtags, no generic ones
    Evidence
      claims newer than the spec
    History
      layout sequence not repeated
      caption overlap under 25 percent
      deck id not reused
```

Examples of how rules are implemented:

| Rule | Implementation |
| --- | --- |
| `sequence-closes` | `messages[-1].to == messages[0].from`, and the last message isn't `fail`. A sequence has to show the outcome. |
| `failure-colour` | A label matching `lost / drop / timeout / fail / never` must have `status: fail`. |
| `code-source` | Whitespace-normalised code must be an exact substring of the cited file, or of a cited evidence excerpt. Invented code is rejected. |
| `code-statement` | The first line must match a statement keyword (`INSERT`, `SELECT`, `const`, `def`, …). |
| `hook-matches-cover` | At least 2 `hook_terms` must appear in the caption's first line. |
| `name-the-items` | The regex `\b(two\|three\|…)\s+(writes\|things\|steps…)\b` flags a vague count, unless a colon follows that names the items. |
| `stale-evidence` | `claim.run_at < spec_updated` means the result was measured before the content changed. |
| `repeat-caption` | Word-3-gram Jaccard similarity above 0.25 against any of the last 8 captions. |

---

## 7. Rendering and layout measurement

Character budgets catch most problems early, but real fonts decide what fits. So every slide is measured in the browser that renders it.

```mermaid
flowchart TD
    S["DeckSpec"] --> D["draw.py<br/>SVG per slide<br/>fonts embedded via @font-face"]
    D --> H["pages/NN.html"]
    H --> P["Playwright launches Edge<br/>offline, 1080×1350, DPR 1"]
    P --> W["Wait for document.fonts.ready<br/>+ 2 animation frames"]
    W --> M["measure.cjs runs in the page"]
    M --> R{"any errors?"}
    R -- no --> X["screenshot PNG<br/>print one-page PDF"]
    R -- yes --> F["findings: layout-*"]
    X --> L["pdf-lib merges pages<br/>carousel.pdf"]
```

**What `measure.cjs` checks, and how**

| Check | Method |
| --- | --- |
| Minimum font size 30px | Computed `font-size` × the SVG screen transform (`getScreenCTM`) scale |
| Text overlap | Bounding boxes of SVG text (`getBBox` transformed into viewport space); line boxes of HTML text via `Range.getClientRects()`; pairwise intersection |
| Clipping | Walk ancestors with `overflow: hidden/clip/auto` and compare boxes |
| Off-canvas | Every text box must sit inside the 1080×1350 slide |
| Wire crossing text | Sample each `[data-route]` path every ~2px with `getPointAtLength` and test against text boxes |
| Prose and code budgets | Count words in `[data-prose]` (max 35) and lines in `[data-code]` (max 10) |
| Fonts loaded | Every font family used must report `loaded` in `document.fonts` |

The original carousel suite also includes a **broken control** slide: 18px text, overlapping labels, a clipping parent and off-canvas text. The checker must report all four, which proves the checks can fail.

---

## 8. Repetition control

Weekly content tends to slide back into the same template. Three history checks run against the last 8 decks, stored in the SQLite `decks` table:

1. **Structural.** The ordered list of slide layouts must differ from every recent deck.
2. **Lexical.** Captions are turned into word-trigram sets with hashtags removed. If Jaccard similarity is above 0.25, the caption is rejected.
3. **Topical.** A deck id can't be reused, and recent topics are skipped during selection.

There are also variety rules within a deck: at most 2 slides per layout, and at least 3 different diagram layouts.

---

## 9. Human review and the post lifecycle

```mermaid
stateDiagram-v2
    [*] --> draft: critic + layout pass
    [*] --> needs_review: findings remain
    draft --> approved: approve
    approved --> posted: mark as posted
    draft --> rejected: reject
    needs_review --> rejected: reject
    approved --> rejected: reject
    posted --> [*]
```

Saving an edit keeps the current state: a `draft` stays `draft`, and `needs_review` stays blocked.

**Approval gates (in `server.py`)**

- `needs_review` can't be approved. Editing the caption doesn't clear it; the spec must be fixed and rebuilt.
- Approval is refused while the caption still contains `[MY TAKE]`. The author's own sentence is required.
- On approval, the **edited** caption goes through the caption rules again: hook, single question and hashtags. A last-minute edit can't bring back a problem the critic already removed.
- Every change is a compare-and-set on `revision` (optimistic concurrency). A stale form returns 409.
- "Mark as posted" is only allowed from `approved`. Posted topics feed back into history.

---

## 10. Local service security

The helper accepts a request that can trigger rendering, so it's locked down even though it only listens on loopback.

| Threat | Mitigation |
| --- | --- |
| Other machines on the network | The server binds only to `127.0.0.1`; n8n reaches it through `host.docker.internal`. |
| Unauthorised trigger of `/plan` | Bearer token stored in `%LOCALAPPDATA%`, compared with `hmac.compare_digest` (constant time). |
| Token leaking in process lists | The installer passes the n8n credential through stdin into a mode-0600 temp file inside the container, never as a command argument. |
| DNS rebinding against the dashboard | The `Host` header must be `localhost:18787` or `127.0.0.1:18787`. |
| Cross-site form posts | Per-process random CSRF token in every review form. |
| Injected content in the dashboard | All output HTML-escaped, plus `Content-Security-Policy: default-src 'self'`, `frame-ancestors 'none'` and `X-Content-Type-Options: nosniff`. |
| Path traversal on assets | Asset paths must match a strict regex (`/asset/YYYY-MM-DD-N/slide-NN.png`). |
| Oversized requests | Review bodies are limited to 24 KB and captions to 3,000 characters. |
| Prompt injection via release notes | Evidence is passed as data, and the model's evidence field is overwritten by the code. |

---

## 11. Reliability: idempotent, crash-safe runs

```mermaid
flowchart TD
    A["POST /plan"] --> B{"week row exists?"}
    B -- yes --> Z["return existing batch<br/>(idempotent)"]
    B -- no --> C["build into drafts/WEEK.working"]
    C --> D{"drafts/WEEK exists?"}
    D -- "yes: crashed after rename,<br/>before DB commit" --> E["reuse the saved plan.json<br/>delete the staging folder"]
    D -- no --> F["atomic rename<br/>WEEK.working → WEEK"]
    E --> G["insert posts, deck, week<br/>in one transaction"]
    F --> G
```

- **Idempotency key:** the Monday date of the ISO week. Running the workflow again, by hand or through an n8n retry, returns the same batch instead of a duplicate.
- **Atomic publish:** files appear in `drafts/` only through a single directory rename.
- **Recovery:** if the process dies between the rename and the database commit, the next run recognises the folder and finishes the commit.
- **Startup:** the installer registers a hidden sign-in launcher, so the helper is running before Monday's trigger fires.

---

## 12. Testing

```powershell
cd weekly-linkedin-agent\agent
python -m unittest deck.test_rules
```

**Mutation-style regression tests.** The Payment Journal spec is the golden fixture and must produce zero findings. Each test deep-copies it, puts back one mistake a real draft made, and asserts that the matching rule fires:

| Test | Mistake put back |
| --- | --- |
| `test_failure_drawn_as_success` | the cover's lost reply marked `success` |
| `test_sequence_stops_halfway` | the final 204 reply removed |
| `test_code_starts_mid_statement` | the snippet starts at `ON CONFLICT` |
| `test_invented_code_without_source` | made-up JavaScript with no source |
| `test_hook_does_not_match_cover` | the caption opens with a different story |
| `test_repeat_of_recent_post` | identical layouts and caption to a deck in history |
| …19 tests in total | |

The end-to-end path (n8n → helper → critic → Edge → dashboard) was checked by triggering the real workflow.

---

## 13. Case study: Payment Journal and webhook idempotency

The reference carousel explains how to make sure a customer is credited once, even when webhooks arrive twice. Its claims are backed by an executable fixture in [`carousel-phase1/sql/`](carousel-phase1/sql).

### The failure being prevented

```mermaid
sequenceDiagram
    participant S as Stripe
    participant H as Webhook handler
    participant P as PostgreSQL

    S->>H: evt_17 payment_intent.succeeded
    H->>P: BEGIN, record_success(), COMMIT
    P-->>H: committed
    H--xS: 2xx lost (connection dropped)
    Note over S: no ack, so it retries
    S->>H: evt_17 again
    H->>P: inbox insert, ON CONFLICT DO NOTHING
    P-->>H: duplicate_event
    H-->>S: 204, balance unchanged
```

### Data model

```mermaid
erDiagram
    ACCOUNT ||--o{ CHECKOUT_PAYMENT : "is credited by"
    CHECKOUT_PAYMENT ||--o{ INBOX : "is reported by"
    CHECKOUT_PAYMENT ||--o| LEDGER : "earns one credit"
    LEDGER ||--|| OUTBOX : "enqueues"

    ACCOUNT {
        text id PK
        text currency
        bigint balance_minor
    }
    CHECKOUT_PAYMENT {
        text order_id PK
        text intent_id UK
        text account_id FK
        bigint expected_minor
    }
    INBOX {
        text event_id PK
        text order_id FK
    }
    LEDGER {
        bigint id PK
        text order_id FK
        text effect_kind
        bigint amount_minor
    }
    OUTBOX {
        bigint ledger_id PK
        jsonb payload
    }
```

### Concepts

| Concept | Implementation |
| --- | --- |
| **Transport deduplication (inbox)** | `inbox.event_id` is the primary key. A repeated delivery of the same event inserts nothing and returns `duplicate_event`. |
| **Business idempotency** | `UNIQUE (order_id, effect_kind)` on `ledger`. Two *different* event IDs about the same payment still produce one credit (`duplicate_effect`). |
| **Conditional side effects** | `INSERT … ON CONFLICT DO NOTHING RETURNING id INTO entry_id`. The balance update and outbox insert run only `IF FOUND`, so only the winning insert moves money. |
| **Transactional outbox** | The outbox row is written in the same transaction as the ledger and balance, so downstream work is recorded only if the credit committed. |
| **Commit, then acknowledge** | The handler returns 2xx only after `COMMIT`. A lost ack causes a redelivery, which is now harmless. |
| **Input validation** | Amount and currency must match the expected order, and an event ID reused for a different order raises an error. |
| **Provider-side idempotency** | Reuse one PaymentIntent per order, and retry an uncertain create with the same idempotency key within 24 hours (Stripe's documented window). |

### The replay test (`carousel-phase1/sql/replay_test.py`)

It runs against a real PostgreSQL 16 in a **disposable, network-isolated Docker container** on memory-backed storage, with no published port. The container is removed afterwards.

| Case | How it's simulated | Expected result |
| --- | --- | --- |
| Same event twice, concurrently | Two sessions; `pg_blocking_pids` confirms the second is waiting on the first | inbox 1, ledger 1, balance +2500, outbox 1 |
| Two event IDs, one payment | Same, with different event IDs | inbox 2, ledger 1, balance +2500, outbox 1 |
| Crash before commit | `pg_terminate_backend` on the open transaction | every count 0 |
| Redelivery after rollback | Deliver again | exactly one credit |
| Ack lost after commit | A real HTTP client closes the socket after `COMMIT`, before the status | one credit |
| Redelivery after a lost ack | Deliver again | HTTP 204, counts unchanged |

All 6 cases pass. Every Stripe and PostgreSQL claim on the slides is mapped to an official source with an exact quote in [`carousel-phase1/evidence/claims.md`](carousel-phase1/evidence/claims.md).

---

## 14. Repository layout

```text
.
├── weekly-linkedin-agent/
│   ├── weekly-drafts.json        # n8n workflow: Schedule + manual trigger -> HTTP Request
│   ├── SETUP.md                  # install and operate
│   ├── decks/README.md           # how to queue a deck; rule table
│   └── agent/
│       ├── server.py             # helper: /plan, dashboard, review gates, SQLite
│       ├── content.py            # topic selection, Ollama drafting + repair loop
│       ├── install.py            # start helper, sign-in launcher, n8n import
│       ├── profile.json          # author profile, voice, privacy rules
│       └── deck/
│           ├── draw.py           # DeckSpec -> SVG, 8 layouts, status colours
│           ├── rules.py          # the critic
│           ├── build.py          # critique -> render -> export -> findings
│           ├── export.cjs        # Playwright + Edge: measure, PNG, PDF
│           ├── measure.cjs       # in-page layout checks
│           ├── test_rules.py     # mutation regression tests
│           └── fixtures/payment-journal/   # golden spec + SQL + test output
├── carousel-phase1/              # Payment Journal: storyboard, SQL, evidence, QA, output
└── intro-post/                   # assets for the post introducing this project
```

---

## 15. Running it

**Requirements:** Windows, Docker Desktop with n8n, Python 3.10+, Ollama with `qwen2.5-coder:7b-instruct`, Microsoft Edge, and Node with `playwright` and `pdf-lib`. Set `DECK_NODE` and `DECK_NODE_PATH` if Node isn't in the default location.

```powershell
cd weekly-linkedin-agent
.\local-setup.cmd start     # start the helper; installs the sign-in launcher
.\local-setup.cmd import    # import the n8n workflow (first time only)
.\local-setup.cmd run       # run this week now
```

Then open http://localhost:18787 to review. To get a high-quality deck, write a spec (start from `agent/deck/fixtures/payment-journal/spec.json`) and place it in `decks/queue/<id>/spec.json` before Monday.

**Notes**

- Nothing posts automatically. Approving and publishing are done by a person.
- Checkout IDs in the case study are illustrative; the database results come from the included replay test.
- Fonts: Space Grotesk, Inter and JetBrains Mono, under the SIL Open Font License.
