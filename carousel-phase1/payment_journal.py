"""Render the authored Payment Journal pages; no network, model, or database access."""
import json
from pathlib import Path
import re

from preview import BROWN, GREEN, INTER, LEAF, LIGHT, MONO, NAVY, PAPER, SAND, SPACE, TERRA
from preview import receipt, receipt_paper

ROOT = Path(__file__).resolve().parent
PAGES = ROOT / "pages"


def text_lines(canvas, x, y, lines, gap=52, size=35, ink=NAVY, prose=True):
    for i,line in enumerate(lines):
        canvas.text(x,y+i*gap,line,size,ink,INTER,460,prose=prose)


def heading(canvas, page, size=80):
    for i,line in enumerate(page["heading"]):
        canvas.text(106,299+105*i,line,size,NAVY,SPACE,675,prose=True,spacing=-3)


def perforate(canvas, y):
    canvas.path(f"M96 {y}H984",BROWN,2,dash="7 11")


def label(canvas,x,y,value,anchor="start"):
    canvas.text(x,y,value,30,BROWN,MONO,520,anchor)


def identity(canvas,page):
    heading(canvas,page)
    text_lines(canvas,110,405,page["lead"])
    for i,(source,relation,target) in enumerate(page["links"]):
        y=614+i*204
        label(canvas,111,y-39,["CHECKOUT","WEBHOOK"][i])
        canvas.tag(135,y+11,source)
        canvas.tag(750,y+11,target)
        canvas.text(540,y+10,relation,34,GREEN if i==0 else NAVY,SPACE,600,"middle")
        canvas.arrow(360,704,y+40,GREEN if i==0 else NAVY,"highlight" if i==0 else "message")
    perforate(canvas,1024)
    text_lines(canvas,111,1124,page["takeaway"],size=39)


def recover(canvas,page):
    heading(canvas,page)
    label(canvas,110,388,page["lead"][0])
    for i,(condition,action) in enumerate(page["branches"]):
        top=468+i*192
        canvas.rect(111,top,854,158,PAPER,GREEN if i==1 else BROWN,4 if i==1 else 1.5,8)
        if i==1:
            canvas.rect(111,top,8,158,GREEN)
        canvas.text(145,top+54,condition,32,GREEN if i==1 else BROWN,MONO,580)
        canvas.text(145,top+119,action,35,NAVY,INTER,510,prose=True)
    perforate(canvas,1072)
    canvas.path("M128 1146L150 1184H106Z",TERRA,3,fill=PAPER)
    canvas.path("M128 1160V1171",TERRA,4)
    canvas.circle(128,1178,2.2,TERRA)
    text_lines(canvas,170,1180,page["takeaway"],size=37,ink=TERRA)


def code(canvas,page):
    heading(canvas,page)
    label(canvas,111,468,page["lead"][0])
    lines=page["code"]
    key=[i for i,line in enumerate(lines) if page["keyLine"] in line]
    if len(key)!=1:
        raise ValueError("keyLine must match exactly one printed code line")
    canvas.rect(111,500,855,40+46*len(lines),NAVY,r=8)
    canvas.parts.append('<g data-code="">')
    for i,line in enumerate(lines):
        canvas.parts.append('<g data-code-line="">')
        if i==key[0]:
            canvas.rect(112,513+46*i,7,40,LIGHT)
        indent=len(line)-len(line.lstrip(" "))
        canvas.text(143+18*indent,543+46*i,line.lstrip(" "),30,LIGHT if i==key[0] else PAPER,MONO,480)
        canvas.parts.append('</g>')
    canvas.parts.append('</g>')
    label(canvas,111,1058,"ONE COMMIT")
    text_lines(canvas,111,1128,page["takeaway"],size=35,gap=50)


def two_events(canvas,page):
    heading(canvas,page)
    text_lines(canvas,111,494,page["lead"],size=33)
    for i,event in enumerate(page["eventIds"]):
        x=203+i*485
        # Event envelopes share the hue of their identifier class.
        canvas.rect(x,576,172,60,SAND,BROWN,2,6)
        canvas.text(x+86,617,event,32,BROWN,MONO,550,"middle")
        center=x+86
        canvas.path(f"M{center} 640V698H540",NAVY,3,route=True)
    canvas.path("M540 698V739m-9 -13l9 13 9 -13",GREEN,6,route=True)
    canvas.rect(255,760,570,70,PAPER,GREEN,3,7)
    canvas.text(540,806,"One full-payment effect",39,GREEN,SPACE,600,"middle")
    canvas.tag(454,849,page["order"])
    perforate(canvas,957)
    for i,(name,result) in enumerate(page["results"]):
        col=i%2
        row=i//2
        x=112+455*col
        y=1027+128*row
        label(canvas,x,y,name)
        canvas.text(x,y+66,result,53,GREEN if name=="LEDGER ROWS" else NAVY,SPACE,640)


def scope(canvas,page):
    heading(canvas,page)
    text_lines(canvas,110,488,page["lead"],size=34)
    for i,(kind,decision) in enumerate(page["rows"]):
        y=600+169*i
        canvas.path(f"M110 {y-55}H970",BROWN,1.5)
        canvas.text(111,y,kind,38,NAVY,SPACE,660)
        canvas.text(111,y+62,decision,34,GREEN if i==0 else NAVY,INTER,460,prose=True)
    perforate(canvas,1072)
    text_lines(canvas,110,1172,page["takeaway"],size=35)


def checklist(canvas,page):
    heading(canvas,page)
    label(canvas,110,391,page["lead"][0])
    for i,(step,result) in enumerate(page["results"]):
        y=523+116*i
        canvas.rect(111,y-34,32,32,PAPER,GREEN,2)
        canvas.path(f"M117 {y-18}l7 7 14 -18",GREEN,3)
        canvas.text(166,y,step,33,NAVY,INTER,510)
        canvas.text(967,y,result,31,GREEN if i==2 else BROWN,MONO,570,"end")
        canvas.path(f"M111 {y+39}H968",BROWN,1.5)
    if any("?" in line for line in page["closing"]):
        raise ValueError("Slides end with a statement; the question lives in the caption")
    text_lines(canvas,111,926,page["closing"],size=40,gap=59)
    perforate(canvas,1068)
    canvas.mark(110,1110,1.25)
    canvas.text(295,1183,page["mascot"],34,BROWN,MONO,470,prose=True)


LAYOUTS={"identities":identity,"recover":recover,"code":code,"two_events":two_events,
         "scope":scope,"checklist":checklist}


def main():
    deck=json.loads((ROOT/"payment-journal.json").read_text(encoding="utf-8"))
    pages=deck["pages"]
    if [p["slide"] for p in pages]!=list(range(1,9)):
        raise ValueError("Expected the eight ordered folios")
    evidence=(ROOT/"evidence"/"claims.md").read_text(encoding="utf-8")
    claim_ids=set(re.findall(r"^\| ([SP]\d+) \|",evidence,flags=re.M))|{"fixture"}
    sql=" ".join((ROOT/"sql"/"webhook.sql").read_text(encoding="utf-8").split())
    PAGES.mkdir(exist_ok=True)
    for p in pages:
        if not p["evidence"] or not set(p["evidence"])<=claim_ids:
            raise ValueError(f"Missing evidence for folio {p['slide']}")
        if "code" in p:
            if not re.match(r"\s*(INSERT|SELECT|UPDATE|DELETE|CREATE|WITH)\b",p["code"][0]):
                raise ValueError("Printed SQL must start at a full statement")
            if len(p["code"])>10 or " ".join(" ".join(p["code"]).split()) not in sql:
                raise ValueError("Printed SQL must be an excerpt from the tested fixture")
        if p["template"] in ("selected_cover","selected_sequence"):
            canvas=receipt(p["slide"])
        else:
            canvas=receipt_paper(p["slide"])
            LAYOUTS[p["template"]](canvas,p)
        canvas.file(f'{p["slide"]:02}',PAGES)


if __name__=="__main__":
    main()
