"""The weekly LinkedIn agent drawn as an n8n-style canvas. Run: python make_workflow.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "weekly-linkedin-agent" / "agent"))
from deck.draw import BROWN, GREEN, INTER, MONO, NAVY, PAPER, SPACE, TERRA, Canvas  # noqa: E402

WHITE, EDGE, WIRE, DOT = "#FFFFFF", "#B9C2A8", "#8A9479", "#D4E4C0"
COLS = [220, 540, 860]
ROWS = [400, 720, 1060]
S = 65  # half node size


def icon(c, kind, x, y, ink):
    p = lambda d, w=4: c.path(d, ink, w)
    if kind == "clock":
        c.circle(x, y, 30, "none", ink, 4); p(f"M{x} {y-18}V{y}L{x+14} {y+10}")
    elif kind == "http":
        c.circle(x, y, 30, "none", ink, 4); p(f"M{x-30} {y}H{x+30}"); p(f"M{x} {y-30}C{x-22} {y-10} {x-22} {y+10} {x} {y+30}C{x+22} {y+10} {x+22} {y-10} {x} {y-30}")
    elif kind == "list":
        for i in range(3):
            c.circle(x - 22, y - 18 + 18 * i, 4, ink); p(f"M{x-8} {y-18+18*i}H{x+28}")
    elif kind == "llm":
        c.rect(x - 24, y - 24, 48, 48, "none", ink, 4, 8)
        for o in (-12, 0, 12):
            p(f"M{x+o} {y-24}v-9M{x+o} {y+24}v9M{x-24} {y+o}h-9M{x+24} {y+o}h9", 3)
        c.text(x, y + 9, "AI", 24, ink, MONO, 700, "middle") if False else p(f"M{x-9} {y+8}L{x} {y-10}L{x+9} {y+8}M{x-5} {y+1}h10", 3)
    elif kind == "shield":
        p(f"M{x} {y-30}L{x+26} {y-18}V{y+2}C{x+26} {y+18} {x+12} {y+27} {x} {y+32}C{x-12} {y+27} {x-26} {y+18} {x-26} {y+2}V{y-18}Z")
        p(f"M{x-11} {y+1}l8 8 15 -17")
    elif kind == "if":
        p(f"M{x-26} {y}H{x-6}C{x+6} {y} {x+6} {y-20} {x+26} {y-20}M{x-6} {y}C{x+6} {y} {x+6} {y+20} {x+26} {y+20}")
        p(f"M{x+16} {y-28}l10 8 -10 8M{x+16} {y+12}l10 8 -10 8")
    elif kind == "screen":
        c.rect(x - 30, y - 24, 60, 40, "none", ink, 4, 4); p(f"M{x-14} {y+28}H{x+14}M{x} {y+16}V{y+28}")
        p(f"M{x-14} {y-4}l7 7 15 -14", 3)
    elif kind == "inbox":
        p(f"M{x-30} {y+2}L{x-20} {y-24}H{x+20}L{x+30} {y+2}V{y+24}H{x-30}Z"); p(f"M{x-30} {y+2}H{x-12}l5 9h14l5 -9H{x+30}")
    elif kind == "share":
        c.circle(x - 18, y, 8, "none", ink, 4); c.circle(x + 18, y - 18, 8, "none", ink, 4); c.circle(x + 18, y + 18, 8, "none", ink, 4)
        p(f"M{x-11} {y-4}L{x+11} {y-14}M{x-11} {y+4}L{x+11} {y+14}", 3)


def node(c, x, y, kind, title, sub, ink=NAVY, trigger=False, outputs=1, check=True):
    if trigger:
        c.path(f"M{x-S+40} {y-S}H{x+S-14}Q{x+S} {y-S} {x+S} {y-S+14}V{y+S-14}Q{x+S} {y+S} {x+S-14} {y+S}H{x-S+40}A65 65 0 0 1 {x-S+40} {y-S}Z",
               EDGE if ink == NAVY else ink, 2.5, WHITE)
    else:
        c.rect(x - S, y - S, 2 * S, 2 * S, WHITE, EDGE if ink == NAVY else ink, 2.5 if ink == NAVY else 4, 14)
    icon(c, kind, x, y, ink)
    if not trigger:
        c.circle(x - S, y, 7, WHITE, WIRE, 2.5)
    for o in ([0] if outputs == 1 else [-25, 25]):
        c.circle(x + S, y + o, 7, WHITE, WIRE, 2.5)
    if check:
        c.circle(x + S - 6, y - S + 6, 15, GREEN)
        c.path(f"M{x+S-13} {y-S+6}l5 5 9 -10", WHITE, 3.5)
    c.text(x, y + S + 42, title, 30, NAVY, SPACE, 640, "middle")
    c.text(x, y + S + 84, sub, 30, BROWN, MONO, 480, "middle")


def wire(c, d, ink=WIRE, dash=""):
    c.path(d, ink, 3.5, dash=dash, route=True)


def arrowhead(c, x, y, ink=WIRE):
    c.path(f"M{x-14} {y-8}L{x-2} {y}L{x-14} {y+8}", ink, 3.5)


def build():
    c = Canvas()
    c.rect(0, 0, 1080, 1350, PAPER)
    for gx in range(30, 1080, 36):
        for gy in range(30, 1350, 36):
            c.circle(gx, gy, 2, DOT)
    c.text(60, 96, "n8n · workflow", 30, BROWN, MONO, 540)
    c.text(1020, 96, "active", 30, GREEN, MONO, 560, "end")
    c.circle(1020 - 128, 86, 8, GREEN)
    c.text(56, 196, "My weekly LinkedIn agent", 62, NAVY, SPACE, 680, prose=True, spacing=-2)
    c.text(60, 252, "Free, local, and it can say no.", 34, BROWN, INTER, 460, prose=True)

    r1, r2, r3 = ROWS
    # row 1: trigger -> helper call -> topic
    for a, b in ((0, 1), (1, 2)):
        wire(c, f"M{COLS[a]+S+7} {r1}H{COLS[b]-S-7}"); arrowhead(c, COLS[b] - S - 7, r1)
    # wrap row 1 -> row 2
    wire(c, f"M{COLS[2]+S+7} {r1}C1040 {r1} 1040 612 950 612H170C95 612 95 {r2} {COLS[0]-S-7} {r2}")
    arrowhead(c, COLS[0] - S - 7, r2)
    # row 2: draft -> critic -> pass?
    for a, b in ((0, 1), (1, 2)):
        wire(c, f"M{COLS[a]+S+7} {r2}H{COLS[b]-S-7}"); arrowhead(c, COLS[b] - S - 7, r2)
    # false: back to the draft step (repair, max 2)
    wire(c, f"M{COLS[2]+S+7} {r2+25}C995 {r2+25} 995 905 925 905H170C62 905 62 {r2} {COLS[0]-S-7} {r2}", TERRA, "11 9")
    c.text(540, 955, "false: repair, max 2", 30, TERRA, MONO, 560, "middle")
    # true: on to render
    wire(c, f"M{COLS[2]+S+7} {r2-25}C1040 {r2-25} 1040 985 955 985H170C80 985 80 {r3} {COLS[0]-S-7} {r3}", GREEN)
    arrowhead(c, COLS[0] - S - 7, r3, GREEN)
    c.text(942, r2 - 42, "true", 30, GREEN, MONO, 560)
    # row 3: render -> review -> post
    for a, b in ((0, 1), (1, 2)):
        wire(c, f"M{COLS[a]+S+7} {r3}H{COLS[b]-S-7}"); arrowhead(c, COLS[b] - S - 7, r3)

    node(c, COLS[0], r1, "clock", "Schedule", "Mon 09:00", trigger=True)
    node(c, COLS[1], r1, "http", "HTTP Request", "POST /plan")
    node(c, COLS[2], r1, "list", "Pick topic", "queue · repos")
    node(c, COLS[0], r2, "llm", "Ollama draft", "qwen2.5 7B")
    node(c, COLS[1], r2, "shield", "Critic", "19 rules", ink=TERRA)
    node(c, COLS[2], r2, "if", "IF passed", "all checks", outputs=2, check=False)
    node(c, COLS[0], r3, "screen", "Edge render", "layout check")
    node(c, COLS[1], r3, "inbox", "Review", "[MY TAKE]")
    node(c, COLS[2], r3, "share", "LinkedIn", "I post it", ink=GREEN, check=False)
    c.text(540, 1300, "n8n · Ollama · Edge · SQLite: all on my laptop", 30, BROWN, MONO, 480, "middle", prose=True)
    return c


(HERE / "workflow").mkdir(exist_ok=True)
(HERE / "workflow" / "pages").mkdir(exist_ok=True)
(HERE / "workflow" / "pages" / "01.html").write_text(build().html("My weekly LinkedIn agent"), encoding="utf-8")
print("written")
