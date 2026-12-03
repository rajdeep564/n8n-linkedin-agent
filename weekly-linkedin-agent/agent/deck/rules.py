"""Critic for DeckSpec: every rule returns a reason and who must fix it (architect or writer).

Each rule exists because a real draft broke it. Keep the reason text specific enough
that a local model can repair the spec from the message alone.
"""
from datetime import datetime
import re
from pathlib import Path

from .draw import LAYOUTS

STATUSES = {"ok", "info", "retry", "success", "fail"}
DIAGRAMS = {"links", "decision", "sequence", "code", "fanin"}
STATEMENT = re.compile(r"\s*(INSERT|SELECT|UPDATE|DELETE|CREATE|WITH|ALTER|BEGIN|const|let|function|async|class|def|import|export|return|if)\b")
GENERIC_TAGS = {"#softwareengineering", "#fullstack", "#webdevelopment", "#coding", "#programming", "#tech"}
VAGUE_COUNT = re.compile(r"\b(?:all\s+)?(two|three|four|five|\d+)\s+(writes|things|steps|parts|pieces|changes)\b(?![^.\n]*:)", re.I)
WORD = re.compile(r"[\w$]+(?:['’-][\w]+)*")
# Character budgets keep text inside the frame at its fixed type size.
LIMITS = {"heading": 18, "cover_heading": 14, "lead": 52, "takeaway": 48, "code": 40, "label": 34,
          "lane_label": 19, "wide_label": 38}


def finding(check, reason, slide=None, route="architect"):
    return {"check": check, "slide": slide, "route": route, "reason": reason}


def _text(slide):
    out = []
    for key, value in slide.items():
        if key in ("layout", "evidence", "key_line", "takeaway_status", "code", "source"):
            continue
        if isinstance(value, str):
            out.append(value)
        elif isinstance(value, list):
            for v in value:
                if isinstance(v, str):
                    out.append(v)
                elif isinstance(v, list):
                    out.extend(x for x in v if isinstance(x, str))
                elif isinstance(v, dict):
                    out.append(str(v.get("label", "")))
        elif isinstance(value, dict):
            out.append(str(value.get("label", "")))
    return out


def _long(values, limit, name, n, out):
    for v in values or []:
        if len(v) > limit:
            out.append(finding("text-budget", f"{name} line '{v}' is {len(v)} characters; keep it under {limit + 1}.", n))


def check_slides(spec, out, root):
    slides = spec.get("slides") or []
    if not 5 <= len(slides) <= 10:
        out.append(finding("slide-count", f"Use 5 to 10 slides; this deck has {len(slides)}."))
    if slides and slides[0].get("layout") != "cover":
        out.append(finding("cover-first", "Slide 1 must use the cover layout.", 1))
    evidence = set(spec.get("evidence", {})) | {c["id"] for c in spec.get("claims", [])}
    counts = {}
    for n, s in enumerate(slides, 1):
        layout = s.get("layout")
        if layout not in LAYOUTS:
            out.append(finding("layout", f"Unknown layout '{layout}'. Use one of: {', '.join(LAYOUTS)}.", n))
            continue
        counts[layout] = counts.get(layout, 0) + 1
        ev = s.get("evidence") or []
        if not ev or not set(ev) <= evidence:
            out.append(finding("evidence", f"Every slide cites declared evidence; unknown or missing: {sorted(set(ev) - evidence) or 'none given'}.", n))
        if any(k in s for k in ("color", "colour", "ink", "fill", "stroke")):
            out.append(finding("no-colours", "Remove colour fields. Set arrow 'status' (ok, info, retry, success, fail); the renderer picks the colour.", n))
        words = len(WORD.findall(" ".join(_text(s))))
        if words > 45:
            out.append(finding("prose-budget", f"{words} words on one slide; cut to 45 or fewer.", n))
        _long(s.get("heading"), LIMITS["cover_heading" if layout == "cover" else "heading"], "Heading", n, out)
        _long(s.get("lead"), LIMITS["lead"], "Lead", n, out)
        _long(s.get("takeaway"), LIMITS["takeaway"], "Takeaway", n, out)
        if not s.get("heading"):
            out.append(finding("heading", "Every slide needs a heading.", n))
        if layout == "code":
            check_code(s, n, out, root, spec)
        else:
            globals()["check_" + layout](s, n, out, root)
    for layout, k in counts.items():
        if k > 2 and layout != "cover":
            out.append(finding("layout-variety", f"'{layout}' is used on {k} slides; use it at most twice."))
    if len(DIAGRAMS & set(counts)) < 3:
        out.append(finding("diagram-variety", f"Use at least 3 different diagram layouts from {sorted(DIAGRAMS)}; found {sorted(DIAGRAMS & set(counts))}."))
    if slides and any("?" in t for t in _text(slides[-1])):
        out.append(finding("closing-statement", "The last slide has a question. End it with a statement and keep the question only in the caption.", len(slides), "writer"))


def _status(value, n, out, where):
    if value not in STATUSES:
        out.append(finding("arrow-status", f"{where} has status '{value}'. Use one of {sorted(STATUSES)}; anything lost or broken is 'fail'.", n))


def check_cover(s, n, out, root):
    f = s.get("flow") or {}
    if not {"from", "to", "label", "status"} <= set(f):
        out.append(finding("cover-flow", "Cover needs flow {from, to, label, status} showing the incident.", n))
    else:
        _status(f["status"], n, out, "Cover flow")
        if re.search(r"lost|drop|fail|timeout|error|missing|never", f["label"], re.I) and f["status"] != "fail":
            out.append(finding("failure-colour", f"Cover flow '{f['label']}' describes a failure; set status 'fail'.", n))
    if not s.get("footer"):
        out.append(finding("cover-footer", "Cover needs a short footer line.", n, "writer"))


def check_links(s, n, out, root):
    for row in s.get("links", []):
        if len(row) != 5:
            out.append(finding("links-shape", "Each link is [label, [id, kind], relation, [id, kind], status].", n))
            continue
        _status(row[4], n, out, f"Link '{row[2]}'")


def check_decision(s, n, out, root):
    b = s.get("branches", [])
    if not 2 <= len(b) <= 3:
        out.append(finding("decision-shape", "A decision slide has 2 or 3 branches [condition, action, chosen].", n))
    if sum(1 for x in b if len(x) == 3 and x[2]) > 1:
        out.append(finding("decision-shape", "Highlight at most one branch.", n))
    for t in s.get("takeaway", []):
        if re.search(r"\b(new|fresh|another|second|duplicate|again)\b.*\b(charge|payment|credit|operation|request)\b", t, re.I) and s.get("takeaway_status") != "warn":
            out.append(finding("warning-style", f"'{t}' describes a risk; set takeaway_status 'warn' so it renders as a warning.", n, "writer"))


def check_sequence(s, n, out, root):
    lanes, msgs = s.get("lanes", []), s.get("messages", [])
    if len(lanes) != 3:
        out.append(finding("sequence-shape", "A sequence uses exactly 3 lanes.", n))
    if not 3 <= len(msgs) <= 8:
        out.append(finding("sequence-shape", f"Use 3 to 8 messages; found {len(msgs)}.", n))
    for m in msgs:
        _status(m.get("status"), n, out, f"Message '{m.get('label')}'")
        if re.search(r"lost|drop|timeout|fail", m.get("label", ""), re.I) and m.get("status") != "fail":
            out.append(finding("failure-colour", f"Message '{m['label']}' is a failure; set status 'fail'.", n))
        span = abs(m.get("from", 0) - m.get("to", 0))
        limit = LIMITS["lane_label"] if span == 1 else LIMITS["wide_label"]
        if len(m.get("label", "")) > limit:
            out.append(finding("text-budget", f"Message label '{m['label']}' exceeds {limit} characters for its span.", n))
    if msgs and msgs[-1].get("to") != msgs[0].get("from"):
        out.append(finding("sequence-closes", f"The sequence stops halfway. End with a reply back to '{lanes[msgs[0].get('from', 0)] if lanes else 'the starter'}' that shows the outcome.", n))
    if msgs and msgs[-1].get("status") == "fail":
        out.append(finding("sequence-closes", "The final message should show the resolved outcome, not the failure.", n))
    if not (isinstance(s.get("footer"), list) and len(s["footer"]) == 2):
        out.append(finding("sequence-footer", "Sequence needs footer [label, value], e.g. ['LEDGER ENTRIES', '1'].", n))


def check_code(s, n, out, root, spec=None):
    rows = s.get("code", [])
    if not rows or len(rows) > 10:
        out.append(finding("code-budget", f"Show 1 to 10 code lines; found {len(rows)}.", n))
        return
    if not STATEMENT.match(rows[0]):
        out.append(finding("code-statement", f"Code starts mid-statement ('{rows[0].strip()}'). Start at the full statement so readers see what runs.", n))
    hits = [v for v in rows if s.get("key_line") and s["key_line"] in v]
    if len(hits) != 1:
        out.append(finding("code-key-line", "Set key_line to text that appears on exactly one printed line: the line that does the work.", n))
    _long(rows, LIMITS["code"], "Code", n, out)
    src = s.get("source")
    if src:
        path = (root / src) if root else Path(src)
        if not path.is_file():
            out.append(finding("code-source", f"Code source '{src}' not found.", n))
        else:
            flat = " ".join(path.read_text(encoding="utf-8").split())
            if " ".join(" ".join(rows).split()) not in flat:
                out.append(finding("code-source", f"Printed code is not an exact excerpt of '{src}'. Copy it, don't paraphrase.", n))
    else:
        flat = " ".join(" ".join(str(v.get("excerpt", "")) for v in (spec or {}).get("evidence", {}).values()).split())
        if " ".join(" ".join(rows).split()) not in flat:
            out.append(finding("code-source", "Code must be quoted exactly from a cited source (set 'source' to a tested file, or copy it from an evidence excerpt). Invented code is not allowed; use another layout instead.", n))


def check_fanin(s, n, out, root):
    if len(s.get("inputs", [])) != 2 or not s.get("result") or not s.get("stats"):
        out.append(finding("fanin-shape", "Fan-in needs 2 inputs, a result and up to 4 stats [label, value, good].", n))


def check_rows(s, n, out, root):
    if not 2 <= len(s.get("rows", [])) <= 3:
        out.append(finding("rows-shape", "Use 2 or 3 rows [kind, decision].", n))


def check_checklist(s, n, out, root):
    if not s.get("results") or not s.get("closing") or not s.get("footer"):
        out.append(finding("checklist-shape", "Checklist needs results [step, result, good], closing lines and a footer.", n))


def check_caption(spec, out):
    cap = spec.get("caption", "")
    spine = spec.get("spine", {})
    q = spine.get("cta_question", "")
    if not q.endswith("?"):
        out.append(finding("cta", "spine.cta_question must be one question ending in '?'.", None, "writer"))
    elif cap.count(q) != 1:
        out.append(finding("cta", "The caption must contain spine.cta_question exactly once.", None, "writer"))
    if cap.count("?") > max(1, q.count("?")):
        out.append(finding("cta", "Ask one question only, the cta_question.", None, "writer"))
    if "[MY TAKE]" not in cap:
        out.append(finding("my-take", "Leave a [MY TAKE] line for Rajdeep's own words.", None, "writer"))
    first = cap.strip().split("\n")[0].lower()
    terms = [t.lower() for t in spine.get("hook_terms", [])]
    if len(terms) < 2:
        out.append(finding("story-spine", "spine.hook_terms needs at least 2 words from the cover incident.", None, "writer"))
    elif sum(t in first for t in terms) < 2:
        out.append(finding("hook-matches-cover", f"Caption opening '{first[:70]}' must tell the cover's incident (use at least 2 of {terms}).", None, "writer"))
    tags = re.findall(r"#\w+", cap)
    if not 2 <= len(tags) <= 5:
        out.append(finding("hashtags", f"Use 2 to 5 topic hashtags; found {len(tags)}.", None, "writer"))
    generic = [t for t in tags if t.lower() in GENERIC_TAGS]
    if generic:
        out.append(finding("hashtags", f"Replace generic hashtags {generic} with ones naming the topic.", None, "writer"))
    for m in VAGUE_COUNT.finditer(cap):
        out.append(finding("name-the-items", f"'{m.group(0)}' is ambiguous; name each item instead of counting.", None, "writer"))
    if "Which detail would you check first" in cap:
        out.append(finding("stock-line", "Remove the stock question; write one specific to this deck.", None, "writer"))


def check_claims(spec, out):
    updated = spec.get("spec_updated")
    for c in spec.get("claims", []):
        if not c.get("run_at") or not c.get("source"):
            out.append(finding("claim-shape", f"Claim {c.get('id')} needs source and run_at.", None))
        elif updated and datetime.fromisoformat(c["run_at"]) < datetime.fromisoformat(updated):
            out.append(finding("stale-evidence", f"Claim {c['id']} ran at {c['run_at']}, before the spec changed ({updated}). Re-run {c['source']}.", None))


def _shingles(text, k=3):
    words = [w.lower() for w in WORD.findall(re.sub(r"#\w+", "", text))]
    return {tuple(words[i:i + k]) for i in range(max(0, len(words) - k + 1))}


def check_history(spec, history, out):
    layouts = [s.get("layout") for s in spec.get("slides", [])]
    mine = _shingles(spec.get("caption", ""))
    for h in history[:8]:
        if h["layouts"] == layouts:
            out.append(finding("repeat-layout", f"Same slide-layout sequence as {h['id']} ({h['week']}). Reorder or swap a diagram type."))
        theirs = _shingles(h["caption"])
        if mine and theirs:
            sim = len(mine & theirs) / len(mine | theirs)
            if sim > 0.25:
                out.append(finding("repeat-caption", f"Caption overlaps {sim:.0%} with {h['id']} ({h['week']}). Write it fresh.", None, "writer"))
    if spec.get("id") in {h["id"] for h in history}:
        out.append(finding("repeat-topic", f"Deck '{spec.get('id')}' was already published."))


def critique(spec, history=(), root=None):
    """Return a list of findings. An empty list means the deck may be rendered."""
    out = []
    for key in ("id", "title", "series", "spine", "slides", "caption"):
        if key not in spec:
            out.append(finding("shape", f"Missing top-level field '{key}'."))
    if out:
        return out
    check_slides(spec, out, root)
    check_caption(spec, out)
    check_claims(spec, out)
    check_history(spec, list(history), out)
    return out
