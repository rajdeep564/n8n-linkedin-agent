"""Draw DeckSpec slides inside the journal frame. Colour comes from arrow status, never from the spec."""
from html import escape
from pathlib import Path

PAPER, SAND, NAVY = "#F0F4E4", "#E4D8B8", "#1E2542"
GREEN, LEAF, LIGHT, BROWN = "#3F6B25", "#70A048", "#9CC470", "#5C4638"
TERRA = "#B4513A"  # failures and warnings only
SPACE, INTER, MONO = "Space", "Inter", "Jet"
FONTS = Path(__file__).resolve().parents[1] / "fonts"

STATUS_INK = {"ok": NAVY, "info": NAVY, "retry": NAVY, "success": GREEN, "fail": TERRA}
TAG_STYLE = {"local": (SAND, NAVY), "provider": (PAPER, GREEN), "event": (SAND, BROWN), "fail": (PAPER, TERRA)}
LANES = [205, 540, 882]


class Canvas:
    def __init__(self):
        self.parts = []

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=2, r=0):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def path(self, d, stroke, sw=3, fill="none", dash="", route=False):
        self.parts.append(f'<path d="{d}" stroke="{stroke}" stroke-width="{sw}" fill="{fill}" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{dash}"'
                          + (' data-route=""' if route else '') + '/>')

    def circle(self, x, y, radius, fill, stroke="none", sw=2):
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def text(self, x, y, value, size=32, ink=NAVY, font=INTER, weight=450, anchor="start", prose=False, spacing=0):
        self.parts.append('<text data-text=""' + (' data-prose=""' if prose else '') +
                          f' x="{x}" y="{y}" font-family="{font}" font-weight="{weight}" font-size="{size}" fill="{ink}" text-anchor="{anchor}" letter-spacing="{spacing}">{escape(value)}</text>')

    def tag(self, x, y, value, kind="local"):
        paper, ink = TAG_STYLE.get(kind, TAG_STYLE["local"])
        w = 36 + len(value) * 19.5
        self.rect(x, y, w, 54, paper, ink, 2, 7)
        self.text(x + w / 2, y + 38, value, 30, ink, MONO, 550, "middle")
        return w

    def arrow(self, x1, x2, y, status="ok"):
        ink = STATUS_INK[status]
        sign = 1 if x2 > x1 else -1
        end = x2 - sign * 15
        thick = status in ("retry", "success")
        self.path(f"M{x1} {y}H{end}", ink, 6 if thick else 3, dash="11 10" if status == "fail" else "", route=True)
        if status == "fail":
            self.path(f"M{end-9} {y-9}l18 18m0 -18l-18 18", ink, 5)
        else:
            self.path(f"M{end-sign*13} {y-9}L{end} {y}l{-sign*13} 9", ink, 4)

    def mark(self, x, y, scale=1.25):
        self.parts.append(f'<g transform="translate({x} {y}) scale({scale})">')
        self.path("M46 84Q48 59 22 39M46 76Q45 52 70 29M45 60V26", BROWN, 6)
        self.path("M29 48Q4 43 3 18Q28 19 29 48Z", "none", 0, LIGHT)
        self.path("M45 37Q28 19 44 0Q61 20 45 37Z", "none", 0, LEAF)
        self.path("M57 44Q61 14 92 12Q86 39 57 44Z", "none", 0, GREEN)
        self.path("M88 81a10 10 0 0 1 20 0Z", NAVY, 2, BROWN)
        self.circle(88, 79, 3, NAVY)
        self.parts.append('</g>')

    def warning(self, x, y):
        self.path(f"M{x+18} {y-34}L{x+40} {y+4}H{x-4}Z", TERRA, 3, fill=PAPER)
        self.path(f"M{x+18} {y-20}V{y-9}", TERRA, 4)
        self.circle(x + 18, y - 2, 2.2, TERRA)

    def html(self, title):
        fonts = "".join("@font-face{font-family:" + a + ";src:url('" + (FONTS / f).as_uri() + "');font-weight:100 900;}"
                        for a, f in [(SPACE, "SpaceGrotesk.ttf"), (INTER, "Inter.ttf"), (MONO, "JetBrainsMono.ttf")])
        return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>' + escape(title) + '</title><style>' + fonts +
                '*{box-sizing:border-box}html,body{margin:0;width:1080px;height:1350px}svg{display:block}text{font-variant-ligatures:none}</style>'
                '<svg data-slide="" xmlns="http://www.w3.org/2000/svg" width="1080" height="1350" viewBox="0 0 1080 1350">'
                + "".join(self.parts) + '</svg></html>')


def frame(series, number):
    c = Canvas()
    c.rect(0, 0, 1080, 1350, SAND)
    x, y, w, h = 64, 69, 952, 1214
    c.rect(x, y, w, h, PAPER, NAVY, 3)
    for edge in (x, x + w):
        for cy in (630, 1068):
            c.circle(edge, cy, 17, SAND, NAVY, 2.5)
            c.rect(edge - 21 if edge == x else edge, cy - 19, 21, 38, SAND)
    c.text(110, 146, series.upper(), 32, BROWN, MONO, 540)
    c.text(962, 146, f"FOLIO {number:02}", 30, BROWN, MONO, 530, "end")
    c.path("M109 180H965M109 188H965", BROWN, 2)
    return c


def lines(c, x, y, values, size=35, gap=52, ink=NAVY, font=INTER, weight=460):
    for i, v in enumerate(values):
        c.text(x, y + i * gap, v, size, ink, font, weight, prose=font != MONO)


def heading(c, s, size=80, top=299, gap=105):
    for i, v in enumerate(s["heading"]):
        c.text(106, top + gap * i, v, size, NAVY, SPACE, 675, prose=True, spacing=-3)
    return top + gap * (len(s["heading"]) - 1)


def perforate(c, y):
    c.path(f"M96 {y}H984", BROWN, 2, dash="7 11")


def label(c, x, y, v, ink=BROWN, anchor="start"):
    c.text(x, y, v, 30, ink, MONO, 520, anchor)


def takeaway(c, s, y=1180):
    if not s.get("takeaway"):
        return
    warn = s.get("takeaway_status") == "warn"
    if warn:
        c.warning(110, y)
    lines(c, 170 if warn else 110, y, s["takeaway"], 37, ink=TERRA if warn else NAVY)


# ---- layouts -------------------------------------------------------------

def cover(c, s):
    for i, v in enumerate(s["heading"]):
        c.text(108, 298 + 138 * i, v, 102, NAVY, SPACE, 670, prose=True, spacing=-5)
    base = 298 + 138 * (len(s["heading"]) - 1)
    lines(c, 112, base + 78, s.get("lead", []), 40)
    perforate(c, 630)
    for i, (name, value, kind) in enumerate(s.get("tags", [])[:2]):
        label(c, 111, 710 + 94 * i, name)
        c.tag(766, 668 + 94 * i, value, kind)
    c.path("M108 851H965", BROWN, 1.5)
    f = s["flow"]
    c.text(111, 954, f["from"], 44, NAVY, SPACE, 620)
    c.text(971, 954, f["to"], 44, NAVY, SPACE, 620, "end")
    c.text(512, 914, f["label"], 30, STATUS_INK[f["status"]], MONO, 550, "middle")
    c.arrow(279, 731, 953, f["status"])
    perforate(c, 1068)
    c.mark(110, 1110)
    c.text(295, 1183, s["footer"], 34, BROWN, MONO, 470, prose=True)


def links(c, s):
    heading(c, s)
    lines(c, 110, 405, s.get("lead", []))
    for i, (name, src, relation, dst, status) in enumerate(s["links"][:3]):
        y = 614 + i * 204
        label(c, 111, y - 39, name)
        c.tag(135, y + 11, src[0], src[1])
        c.tag(750, y + 11, dst[0], dst[1])
        c.text(540, y + 10, relation, 34, STATUS_INK[status], SPACE, 600, "middle")
        c.arrow(360, 704, y + 40, status)
    perforate(c, 1024)
    lines(c, 111, 1124, s.get("takeaway", []), 39)


def decision(c, s):
    heading(c, s)
    label(c, 110, 388, s["lead"][0])
    for i, (cond, action, chosen) in enumerate(s["branches"][:3]):
        top = 468 + i * 192
        c.rect(111, top, 854, 158, PAPER, GREEN if chosen else BROWN, 4 if chosen else 1.5, 8)
        if chosen:
            c.rect(111, top, 8, 158, GREEN)
        c.text(145, top + 54, cond, 32, GREEN if chosen else BROWN, MONO, 580)
        c.text(145, top + 119, action, 35, NAVY, INTER, 510, prose=True)
    perforate(c, 1072)
    takeaway(c, s)


def sequence(c, s):
    heading(c, s, 99, 300, 134)
    c.text(110, 511, s["lead"][0], 34, BROWN, INTER, 460, prose=True)
    msgs = s["messages"]
    first, gap, header = 652, 66, 574
    last = first + gap * (len(msgs) - 1)
    for actor, x in zip(s["lanes"], LANES):
        c.text(x, header, actor, 32, NAVY, SPACE, 650, "middle")
        c.path(f"M{x} {header+24}V{last+23}", BROWN, 1.8, dash="4 9")
    for i, m in enumerate(msgs):
        y = first + i * gap
        x1, x2 = LANES[m["from"]], LANES[m["to"]]
        mid = (x1 + x2) / 2
        status = m["status"]
        mono = m["label"].startswith("evt") or "_" in m["label"]
        ink = STATUS_INK[status]
        if m["label"].startswith("evt"):
            w = 36 + len(m["label"]) * 18
            c.rect(mid - w / 2, y - 60, w, 45, SAND, r=5)
            ink = BROWN
        c.text(mid, y - 26, m["label"], 30, ink, MONO if mono else INTER, 650 if status in ("retry", "success") else 460, "middle")
        c.arrow(x1, x2, y, status)
    perforate(c, 1161)
    name, value = s["footer"]
    label(c, 110, 1230, name)
    c.text(965, 1230, value, 48, NAVY, SPACE, 650, "end")


def code(c, s):
    heading(c, s)
    label(c, 111, 468, s["lead"][0])
    rows = s["code"]
    key = [i for i, v in enumerate(rows) if s["key_line"] in v]
    c.rect(111, 500, 855, 40 + 46 * len(rows), NAVY, r=8)
    c.parts.append('<g data-code="">')
    for i, v in enumerate(rows):
        c.parts.append('<g data-code-line="">')
        if key and i == key[0]:
            c.rect(112, 513 + 46 * i, 7, 40, LIGHT)
        indent = len(v) - len(v.lstrip(" "))
        c.text(143 + 18 * indent, 543 + 46 * i, v.lstrip(" "), 30, LIGHT if key and i == key[0] else PAPER, MONO, 480)
        c.parts.append('</g>')
    c.parts.append('</g>')
    label(c, 111, 1058, s.get("label", "ONE COMMIT"))
    lines(c, 111, 1128, s.get("takeaway", []), 35, 50)


def fanin(c, s):
    heading(c, s)
    lines(c, 111, 494, s.get("lead", []), 33)
    for i, ev in enumerate(s["inputs"][:2]):
        x = 203 + i * 485
        c.rect(x, 576, 172, 60, SAND, BROWN, 2, 6)
        c.text(x + 86, 617, ev, 32, BROWN, MONO, 550, "middle")
        c.path(f"M{x+86} 640V698H540", NAVY, 3, route=True)
    c.path("M540 698V739m-9 -13l9 13 9 -13", GREEN, 6, route=True)
    c.rect(255, 760, 570, 70, PAPER, GREEN, 3, 7)
    c.text(540, 806, s["result"], 39, GREEN, SPACE, 600, "middle")
    if s.get("tag"):
        w = 36 + len(s["tag"]) * 19.5
        c.tag(540 - w / 2, 849, s["tag"], "local")
    perforate(c, 957)
    for i, (name, value, good) in enumerate(s["stats"][:4]):
        x, y = 112 + 455 * (i % 2), 1027 + 128 * (i // 2)
        label(c, x, y, name)
        c.text(x, y + 66, value, 53, GREEN if good else NAVY, SPACE, 640)


def rows(c, s):
    heading(c, s)
    lines(c, 110, 488, s.get("lead", []), 34)
    for i, (kind, decision_) in enumerate(s["rows"][:3]):
        y = 600 + 169 * i
        c.path(f"M110 {y-55}H970", BROWN, 1.5)
        c.text(111, y, kind, 38, NAVY, SPACE, 660)
        c.text(111, y + 62, decision_, 34, NAVY, INTER, 460, prose=True)
    perforate(c, 1072)
    takeaway(c, s, 1172)


def checklist(c, s):
    heading(c, s)
    label(c, 110, 391, s["lead"][0])
    for i, (step, result, good) in enumerate(s["results"][:4]):
        y = 523 + 116 * i
        c.rect(111, y - 34, 32, 32, PAPER, GREEN, 2)
        c.path(f"M117 {y-18}l7 7 14 -18", GREEN, 3)
        c.text(166, y, step, 33, NAVY, INTER, 510)
        c.text(967, y, result, 31, GREEN if good else BROWN, MONO, 570, "end")
        c.path(f"M111 {y+39}H968", BROWN, 1.5)
    lines(c, 111, 926, s["closing"], 40, 59)
    perforate(c, 1068)
    c.mark(110, 1110)
    c.text(295, 1183, s["footer"], 34, BROWN, MONO, 470, prose=True)


LAYOUTS = {"cover": cover, "links": links, "decision": decision, "sequence": sequence, "code": code,
           "fanin": fanin, "rows": rows, "checklist": checklist}


def draw(spec, number):
    s = spec["slides"][number - 1]
    c = frame(spec["series"], number)
    LAYOUTS[s["layout"]](c, s)
    return c.html(spec["title"])
