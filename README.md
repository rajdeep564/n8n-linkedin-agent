# n8n LinkedIn agent

A weekly LinkedIn carousel pipeline that runs entirely on a laptop and is allowed to say no.

![Workflow](intro-post/n8n-workflow.png)

Every Monday at 09:00 IST, n8n calls a local Python helper:

1. **Pick a topic.** It uses a deck queued in `decks/queue/` first. Otherwise it picks a fresh official release from repos I follow, or one of my portfolio topics.
2. **Draft.** A local LLM (Ollama, qwen2.5-coder 7B) writes a `DeckSpec`: JSON describing each slide's layout, diagram and caption.
3. **Critique.** 19 rules check the spec, and each one gives a reason the model can act on. The model gets up to 2 repair rounds.
4. **Render and measure.** Edge renders each slide and measures it: no text under 30px, no overlaps, no clipping, and no wire crossing a label.
5. **Review.** The deck lands in a local dashboard. It can't be approved until a `[MY TAKE]` line is replaced with my own words, and I post it myself.

Every rule exists because a real draft broke it: a lost reply drawn in green, a sequence diagram that stopped before the outcome, code that started mid-statement, a caption that opened with a different story than the cover. See [`weekly-linkedin-agent/decks/README.md`](weekly-linkedin-agent/decks/README.md).

![Rejected](intro-post/image-2-rejected.png)

## What's here

| Folder | Contents |
| --- | --- |
| [`weekly-linkedin-agent/`](weekly-linkedin-agent) | The agent: n8n workflow, local helper and dashboard (`agent/server.py`), topic picking and LLM drafting (`agent/content.py`), and the deck renderer, critic, exporter and tests (`agent/deck/`). |
| [`carousel-phase1/`](carousel-phase1) | **Payment Journal**, the reference carousel on webhook idempotency with Stripe and Postgres. It includes the SQL fixture, a replay test that runs in a disposable Postgres container, an evidence ledger with source quotes, and the exported PDF. |
| [`intro-post/`](intro-post) | The images and caption for the post that introduces this project. |

## Run the checks

```powershell
cd weekly-linkedin-agent\agent
python -m unittest deck.test_rules
```

The Payment Journal fixture must pass. Each test puts back a mistake a real draft made and expects the matching rule to catch it.

Rendering and layout measurement use Microsoft Edge with Playwright and pdf-lib. Set `DECK_NODE` and `DECK_NODE_PATH` if your Node with those packages isn't in the default location. Setup for the n8n workflow and helper is in [`weekly-linkedin-agent/SETUP.md`](weekly-linkedin-agent/SETUP.md).

## Notes

- Nothing posts automatically. The pipeline drafts and checks; a person approves and publishes.
- The checkout IDs in the carousel are illustrative. The database results come from the included replay test.
- Fonts: Space Grotesk, Inter and JetBrains Mono, under the SIL Open Font License (license files are next to each font).
