"""Images for the intro post, drawn with the carousel's own frame. Run: python make_images.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "weekly-linkedin-agent" / "agent"))
from deck.draw import BROWN, GREEN, INTER, MONO, NAVY, PAPER, SAND, SPACE, TERRA, frame, perforate, label  # noqa: E402

PAGES = HERE / "pages"
PAGES.mkdir(exist_ok=True)


def down(c, y1, y2, ink=NAVY):
    c.path(f"M540 {y1}V{y2-12}", ink, 3, route=True)
    c.path(f"M531 {y2-21}L540 {y2-8}L549 {y2-21}", ink, 4)


def pipeline():
    c = frame("Agent log", 1)
    c.text(106, 299, "Most drafts", 80, NAVY, SPACE, 675, prose=True, spacing=-3)
    c.text(106, 404, "don't make it.", 80, NAVY, SPACE, 675, prose=True, spacing=-3)
    c.text(110, 476, "My weekly LinkedIn pipeline.", 34, BROWN, INTER, 460, prose=True)
    steps = [("n8n · Monday 09:00", None, BROWN), ("Local LLM drafts a carousel", None, NAVY),
             ("Critic checks it", "19 rules", TERRA), ("Edge renders + measures", None, NAVY),
             ("My review queue", None, GREEN)]
    y = 528
    for i, (text, tag, ink) in enumerate(steps):
        h = 84
        width = 640
        c.rect(111, y, width, h, PAPER, ink, 4 if ink in (TERRA, GREEN) else 1.5, 8)
        mono = i == 0
        c.text(143, y + 54, text, 32 if mono else 34, ink if ink != NAVY else NAVY, MONO if mono else SPACE, 600)
        if tag:
            c.text(723, y + 54, tag, 30, TERRA, MONO, 560, "end")
        if i == 2:  # rejection loop back to the draft step
            c.path(f"M751 {y+42}H846V{y-74}H763", TERRA, 3, dash="11 10", route=True)
            c.path(f"M776 {y-83}L763 {y-74}L776 {y-65}", TERRA, 4)
            c.text(866, y - 6, "fail:", 30, TERRA, MONO, 560)
            c.text(866, y + 34, "repair", 30, TERRA, MONO, 560)
            c.text(866, y + 74, "max 2", 30, TERRA, MONO, 560)
        if i < len(steps) - 1:
            c.path(f"M431 {y+h}V{y+h+24}", NAVY, 3, route=True)
            c.path(f"M422 {y+h+15}L431 {y+h+27}L440 {y+h+15}", NAVY, 4)
        y += h + 32
    perforate(c, 1130)
    c.mark(110, 1150, 1.0)
    c.text(260, 1222, "Nothing ships unchecked.", 34, BROWN, MONO, 470, prose=True)
    return c


def rejected():
    c = frame("Agent log", 2)
    c.text(106, 299, "Rejected.", 96, TERRA, SPACE, 675, prose=True, spacing=-4)
    label(c, 110, 380, "qwen2.5-coder 7B · n8n release deck")
    reasons = [("Cover heading too long", "17 > 14 chars"),
               ("Code was invented", "no source"),
               ("Question on the last slide", "move it"),
               ("Same layouts as last week", "repeat")]
    y = 500
    for kind, why in reasons:
        c.path(f"M118 {y-30}l22 22m0 -22l-22 22", TERRA, 5)
        c.text(166, y, kind, 34, NAVY, INTER, 520, prose=True)
        c.text(967, y, why, 30, TERRA, MONO, 560, "end")
        c.path(f"M111 {y+42}H968", BROWN, 1.5)
        y += 120
    perforate(c, 1000)
    label(c, 110, 1080, "ATTEMPTS")
    c.text(965, 1080, "3 / 3", 48, NAVY, SPACE, 650, "end")
    label(c, 110, 1180, "SENT TO ME")
    c.text(965, 1180, "Blocked", 48, TERRA, SPACE, 650, "end")
    return c


for n, build in enumerate([pipeline, rejected], 1):
    (PAGES / f"{n:02}.html").write_text(build().html("Agent log"), encoding="utf-8")
shutil.copyfile(HERE.parent / "carousel-phase1" / "output" / "slide-01.png", HERE / "image-3-coming-this-week.png")
print("pages written")
