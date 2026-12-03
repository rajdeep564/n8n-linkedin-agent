# Carousel decks

Each Monday the agent makes **one carousel**. It picks the topic in this order:

1. **A spec you queued.** Put it in `decks/queue/<deck-id>/spec.json`, plus any file a code slide quotes (for example `webhook.sql`). Folders are used in alphabetical order. After a spec builds cleanly, its folder moves to `decks/used/`.
2. **A local-model draft about a fresh official release** from the repositories listed in `agent/content.py`.
3. **A local-model draft about one of your public topics** from `agent/profile.json` that hasn't come up recently.

Every deck goes through the critic in `agent/deck/rules.py`, then an Edge layout check: no text under 30px, no overlap, no clipping, nothing outside the slide. A model draft gets up to 2 repair rounds using the critic's reasons. If problems remain, the post shows up as **NEEDS_REVIEW** with the list of issues, and you can't approve it.

## The rules (each one exists because a real draft broke it)

| Rule | Catches |
| --- | --- |
| `failure-colour`, `no-colours` | A lost reply drawn in green; a model choosing hex colours. Arrows declare a `status` (`ok`, `info`, `retry`, `success`, `fail`) and the renderer picks the colour. |
| `sequence-closes` | A sequence diagram that stops before the outcome. The last message must go back to the first sender. |
| `code-statement`, `code-key-line`, `code-source` | Code that starts mid-statement, a highlight on the wrong line, or code that isn't an exact excerpt of its source file. |
| `warning-style` | A risk ("a new key can mean a second charge") shown as a neutral note. |
| `closing-statement`, `cta` | The question repeated on the last slide, or more than one question in the caption. |
| `hook-matches-cover` | A caption that opens with a different story from the cover. |
| `name-the-items` | Vague counts like "all three writes". |
| `my-take` | A caption with no `[MY TAKE]` slot. Approval stays blocked until you replace it. |
| `stale-evidence` | Test results older than the last change to the spec. |
| `layout-variety`, `diagram-variety` | The same layout on every slide, or fewer than 3 kinds of diagram. |
| `repeat-layout`, `repeat-caption`, `repeat-topic` | A deck too close to any of the last 8. |
| `text-budget`, `prose-budget` | Lines too long for the frame, or too many words on a slide. |

Run the regression tests after changing any rule:

```powershell
cd agent; python -m unittest deck.test_rules
```

The reference deck is `agent/deck/fixtures/payment-journal/spec.json`. Copy it as a starting point when writing a new spec by hand or with GPT.
