"""Build the six direction proofs. Sequence geometry depends only on actor and message order."""
from html import escape
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE/"preview-spec.json").read_text(encoding="utf-8"))
OUT = HERE/"previews"
PAPER, SAND, NAVY = "#F0F4E4", "#E4D8B8", "#1E2542"
GREEN, LEAF, LIGHT, BROWN = "#3F6B25", "#70A048", "#9CC470", "#5C4638"
TERRA = "#B4513A"  # failure only: lost replies, warnings
SPACE, INTER, MONO = "Space", "Inter", "Jet"


class Canvas:
    def __init__(self, background):
        self.parts = []
        self.rect(0, 0, 1080, 1350, background)

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=2, r=0):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def path(self, d, stroke, sw=3, fill="none", dash="", route=False):
        self.parts.append(f'<path d="{d}" stroke="{stroke}" stroke-width="{sw}" fill="{fill}" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{dash}"'+(' data-route=""' if route else '')+'/>')

    def circle(self, x, y, radius, fill, stroke="none", sw=2):
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def text(self, x, y, value, size=32, ink=NAVY, font=INTER, weight=450, anchor="start", prose=False, spacing=0):
        self.parts.append(f'<text data-text=""'+(' data-prose=""' if prose else '')+f' x="{x}" y="{y}" font-family="{font}" font-weight="{weight}" font-size="{size}" fill="{ink}" text-anchor="{anchor}" letter-spacing="{spacing}">{escape(value)}</text>')

    def tag(self, x,y, value):
        style=SPEC["identifiers"][value]
        w=36+len(value)*19.5
        self.rect(x,y,w,54,style["paper"],style["ink"],2,7)
        self.text(x+w/2,y+38,value,30,style["ink"],MONO,550,"middle")

    def arrow(self,x1,x2,y,ink,state="message"):
        sign=1 if x2>x1 else -1
        end=x2-sign*15
        self.path(f"M{x1} {y}H{end}",ink,6 if state in ("highlight","retry","success") else 3,dash="11 10" if state=="lost" else "",route=True)
        if state=="lost":
            self.path(f"M{end-9} {y-9}l18 18m0 -18l-18 18",ink,5)
        else:
            self.path(f"M{end-sign*13} {y-9}L{end} {y}l{-sign*13} 9",ink,4)

    def mark(self,x,y,scale=1):
        self.parts.append(f'<g transform="translate({x} {y}) scale({scale})">')
        self.path("M46 84Q48 59 22 39M46 76Q45 52 70 29M45 60V26",BROWN,6)
        self.path("M29 48Q4 43 3 18Q28 19 29 48Z","none",0,LIGHT)
        self.path("M45 37Q28 19 44 0Q61 20 45 37Z","none",0,LEAF)
        self.path("M57 44Q61 14 92 12Q86 39 57 44Z","none",0,GREEN)
        self.path("M88 81a10 10 0 0 1 20 0Z",NAVY,2,BROWN)
        self.circle(88,79,3,NAVY)
        self.path("M99 72l-2 9",PAPER,2)
        self.parts.append('</g>')

    def file(self, name, folder=OUT):
        fonts="".join("@font-face{font-family:"+alias+";src:url('../fonts/"+filename+".ttf');font-weight:100 900;}" for alias,filename in [(SPACE,"SpaceGrotesk"),(INTER,"Inter"),(MONO,"JetBrainsMono")])
        html='<!doctype html><html lang="en"><meta charset="utf-8"><title>'+escape(SPEC["title"])+'</title><style>'+fonts+'*{box-sizing:border-box}html,body{margin:0;width:1080px;height:1350px}svg{display:block}</style><svg data-slide="" xmlns="http://www.w3.org/2000/svg" width="1080" height="1350" viewBox="0 0 1080 1350">'+''.join(self.parts)+'</svg></html>'
        (folder/(name+".html")).write_text(html,encoding="utf-8")


def seq(c, xs, header_y, first_y, gap, variant):
    dark=variant=="b"
    ink=PAPER if dark else NAVY
    accent=LIGHT if dark else GREEN
    for i,(actor,x) in enumerate(zip(SPEC["sequence"]["lanes"],xs)):
        c.text(x,header_y,actor,32,ink,MONO if dark else SPACE,650,"middle")
        last_y=first_y+gap*(len(SPEC["sequence"]["messages"])-1)
        c.path(f"M{x} {header_y+24}V{last_y+23}",LEAF if dark else BROWN,1.8,dash="4 9")
    for i,m in enumerate(SPEC["sequence"]["messages"]):
        y=first_y+i*gap
        x1,x2=xs[m["from"]],xs[m["to"]]
        mid=(x1+x2)/2
        state=m["state"]
        stroke={"highlight":accent,"success":accent,"lost":TERRA}.get(state,ink)
        if dark:
            c.text(81,y+8,f"{i+1:02}",30,LIGHT if state=="highlight" else SAND,MONO)
        if m["label"].startswith("evt_17"):
            text_color=SPEC["identifiers"]["evt_17"]["ink"]
            w=260 if state in ("highlight","retry") else 154
            c.rect(mid-w/2,y-60,w,45,SAND,r=5)
        else:
            text_color=stroke
        c.text(mid,y-26,m["label"],30,text_color,MONO if dark or m["label"].startswith("evt") or "_" in m["label"] else INTER,650 if state in ("highlight","retry","success") else 460,"middle")
        c.arrow(x1,x2,y,stroke,state)


def journal(slide):
    c=Canvas(PAPER)
    c.rect(66,60,12,34,GREEN)
    c.text(98,88,"SYSTEMS FIELDNOTES",30,NAVY,MONO,550)
    c.text(1010,88,f"0{slide} / 08",30,NAVY,MONO,500,"end")
    c.path("M66 115H1014",NAVY,2)
    if slide==1:
        c.text(66,225,"WEBHOOK RETRIES",32,GREEN,MONO)
        c.text(58,362,"One charge.",125,NAVY,SPACE,680,prose=True,spacing=-7)
        c.text(58,530,"No reply.",125,GREEN,SPACE,680,prose=True,spacing=-7)
        c.text(70,618,"The payment succeeded. Checkout timed out.",38,NAVY,INTER,450,prose=True)
        c.rect(66,682,948,398,"none",NAVY,2,16)
        c.text(99,749,"ILLUSTRATIVE CHECKOUT",30,GREEN,MONO)
        c.text(114,851,"Checkout",39,NAVY,SPACE,650)
        c.text(961,851,"Stripe",39,NAVY,SPACE,650,"end")
        c.text(540,825,"Confirm",30,NAVY,MONO,450,"middle")
        c.arrow(320,790,850,NAVY)
        c.text(540,912,"Response lost",32,GREEN,INTER,620,"middle")
        c.arrow(790,320,940,GREEN,"lost")
        c.tag(116,980,"order_42")
        c.tag(814,980,"pi_42")
        c.rect(0,1150,1080,200,SAND)
        c.mark(66,1182,1.2)
        c.text(232,1245,"Receipt went astray.",32,BROWN,MONO,450,prose=True)
        c.text(1010,1305,"RAJDEEP CHAVDA",30,NAVY,MONO,500,"end")
    else:
        c.text(66,203,"WEBHOOK RECEIVER",32,GREEN,MONO)
        c.text(60,310,"The commit held.",91,NAVY,SPACE,660,prose=True,spacing=-5)
        c.text(60,434,"The reply vanished.",91,GREEN,SPACE,660,prose=True,spacing=-5)
        seq(c,[174,538,906],524,633,84,"a")
        c.rect(0,1213,1080,137,SAND)
        c.text(66,1271,"ONE TRANSACTION",30,BROWN,MONO,520)
        c.text(66,1323,"Ledger entry + balance change + outbox row",36,NAVY,SPACE,580,prose=True)
    return c


def terminal(slide):
    c=Canvas(NAVY)
    c.rect(54,52,972,1246,"none",LEAF,2,12)
    for i,color in enumerate([LIGHT,LEAF,GREEN]):
        c.circle(91+28*i,97,8,color)
    c.text(195,110,"~/payments/trace",32,PAPER,MONO)
    c.text(986,110,f"0{slide}/08",32,LIGHT,MONO,550,"end")
    c.path("M55 144H1025",LEAF,2)
    if slide==1:
        c.text(94,239,"CHECKOUT NETWORK TRACE",30,LIGHT,MONO,550)
        c.text(80,415,"TIMEOUT",148,PAPER,SPACE,720,prose=True,spacing=-6)
        c.rect(87,461,10,95,LIGHT)
        c.text(126,496,"Stripe completed the payment.",38,PAPER,INTER,470,prose=True)
        c.text(126,551,"The client never saw the response.",38,PAPER,INTER,470,prose=True)
        for i,(clock,action,id_) in enumerate([("T0","Request sent","order_42"),("T1","Payment succeeded","pi_42"),("T2","Response lost",None)]):
            y=716+i*113
            c.path(f"M88 {y-63}H987",LEAF,1.5)
            c.text(104,y,clock,30,LIGHT,MONO,560)
            c.text(220,y,action,38,PAPER,SPACE,560)
            if id_:
                c.tag(758,y-41,id_)
            else:
                c.arrow(761,936,y-10,LIGHT,"lost")
        c.path("M88 1021H987",LEAF,1.5)
        c.rect(84,1114,910,134,PAPER,r=8)
        c.mark(103,1134,1.05)
        c.text(260,1195,"Still waiting on that ACK.",32,NAVY,MONO,500,prose=True)
    else:
        c.text(92,224,"WEBHOOK RECEIVER",30,LIGHT,MONO,550)
        c.text(88,334,"Replay trace",92,PAPER,SPACE,660,prose=True,spacing=-4)
        c.text(94,403,"The handler commits before acknowledging.",35,SAND,INTER,450,prose=True)
        seq(c,[243,570,899],515,619,81,"b")
        c.rect(84,1175,912,83,LIGHT,r=5)
        c.text(107,1231,"ledger 1   |   balance +2500   |   outbox 1",30,NAVY,MONO,550)
    return c


def receipt_paper(slide):
    c=Canvas(SAND)
    x,y,w,h=64,69,952,1214
    c.rect(x,y,w,h,PAPER,NAVY,3)
    for edge in (x,x+w):
        for cy in (630,1068):
            c.circle(edge,cy,17,SAND,NAVY,2.5)
            c.rect(edge-21 if edge==x else edge,cy-19,21,38,SAND)
    c.text(110,146,"PAYMENT JOURNAL",32,BROWN,MONO,540)
    c.text(962,146,f"FOLIO 0{slide}",30,BROWN,MONO,530,"end")
    c.path("M109 180H965M109 188H965",BROWN,2)
    return c


def receipt(slide):
    c=receipt_paper(slide)
    if slide==1:
        c.text(108,298,"The missing",102,NAVY,SPACE,670,prose=True,spacing=-5)
        c.text(108,436,"receipt.",102,NAVY,SPACE,670,prose=True,spacing=-5)
        c.text(112,514,"Payment succeeded at Stripe.",40,NAVY,INTER,430,prose=True)
        c.text(112,566,"Checkout lost the response.",40,NAVY,INTER,430,prose=True)
        c.path("M92 630H987",BROWN,2,dash="7 11")
        c.text(111,710,"PURCHASE",30,BROWN,MONO)
        c.tag(766,668,"order_42")
        c.text(111,804,"PAYMENT INTENT",30,BROWN,MONO)
        c.tag(766,762,"pi_42")
        c.path("M108 851H965",BROWN,1.5)
        c.text(111,954,"Stripe",44,NAVY,SPACE,620)
        c.text(971,954,"Checkout",44,NAVY,SPACE,620,"end")
        c.text(512,914,"Reply lost",30,TERRA,MONO,550,"middle")
        c.arrow(279,731,953,TERRA,"lost")
        c.path("M92 1068H987",BROWN,2,dash="7 11")
        c.mark(110,1110,1.25)
        c.text(295,1183,"Keep the receipt.",34,BROWN,MONO,470,prose=True)
    else:
        c.text(104,300,"Already on",99,NAVY,SPACE,675,prose=True,spacing=-5)
        c.text(104,434,"the books.",99,NAVY,SPACE,675,prose=True,spacing=-5)
        c.text(110,511,"Redelivery finds the original credit.",34,BROWN,INTER,460,prose=True)
        seq(c,[205,540,882],574,652,66,"c")
        c.path("M111 1161H965",BROWN,2,dash="7 11")
        c.text(110,1230,"LEDGER ENTRIES",30,BROWN,MONO,550)
        c.text(965,1230,"1",48,NAVY,SPACE,650,"end")
    return c


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    for name,style in [("a",journal),("b",terminal),("c",receipt)]:
        for slide_number in SPEC["previewSlides"]:
            style(slide_number).file(name+str(slide_number))
