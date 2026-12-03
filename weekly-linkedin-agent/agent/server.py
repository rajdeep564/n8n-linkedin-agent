from datetime import datetime, timedelta, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import threading
from urllib.parse import parse_qs, urlsplit

from content import make_plan, retire
from deck.build import build
from deck.rules import check_caption

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"drafts"
DATA=Path(os.environ["LOCALAPPDATA"])/"RajdeepLinkedInAgent"
DATA.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)
TOKEN=(DATA/"schedule.key").read_text(encoding="utf-8").strip()
CSRF=secrets.token_urlsafe(32)
IST=timezone(timedelta(hours=5,minutes=30))
lock=threading.Lock()
PORT=18787

def db():
    conn=sqlite3.connect(DATA/"history.sqlite",timeout=10)
    conn.row_factory=sqlite3.Row
    return conn

with db() as conn:
    conn.execute("CREATE TABLE IF NOT EXISTS posts(id TEXT PRIMARY KEY, week TEXT, topic TEXT, status TEXT, caption TEXT, revision INTEGER, posted TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS weeks(week TEXT PRIMARY KEY)")
    conn.execute("CREATE TABLE IF NOT EXISTS decks(id TEXT, week TEXT, topic TEXT, layouts TEXT, caption TEXT)")

def history(conn):
    """Recent decks, newest first, for the repetition checks."""
    return [dict(id=r["id"],week=r["week"],topic=r["topic"],layouts=json.loads(r["layouts"]),caption=r["caption"])
            for r in conn.execute("SELECT * FROM decks ORDER BY week DESC LIMIT 8")]

def generate():
    now=datetime.now(IST)
    monday=now.date()-timedelta(days=now.weekday())
    week=monday.isoformat()
    with lock, db() as conn:
        if conn.execute("SELECT 1 FROM weeks WHERE week=?",(week,)).fetchone():
            return dict(week=week,created=False,review="http://localhost:18787/")
        past=history(conn)
        plan=make_plan(monday,now,past)
        spec=plan.pop("spec")
        root=plan.pop("root")
        stage=OUT/(week+".working")
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir()
        result=build(spec,stage/"1",past,root) if spec.get("slides") else dict(status="needs_review",findings=plan.get("model_findings",[]))
        pid=week+"-1"
        sources=[v.get("url") for v in spec.get("evidence",{}).values() if v.get("url")]
        plan["posts"]=[dict(id=pid,key=spec.get("id","draft"),title=spec.get("title",spec.get("topic","Draft")),kind="Carousel · "+str(len(spec.get("slides",[])))+" slides",
                            slot=week+" · post on Tuesday 12:30 IST",url=sources[0] if sources else "",caption=spec.get("caption",""),
                            status=result["status"],findings=result["findings"],slides=len(spec.get("slides",[])))]
        (stage/"plan.json").write_text(json.dumps(plan,indent=2,ensure_ascii=False,default=str),encoding="utf-8")
        dest=OUT/week
        if dest.exists():
            # Recover the narrow crash window between a completed render and DB commit.
            saved=json.loads((dest/"plan.json").read_text(encoding="utf-8"))
            if saved["week"]!=week:
                raise ValueError("Unexpected week folder")
            plan=saved
            shutil.rmtree(stage)
        else:
            stage.rename(dest)
        for p in plan["posts"]:
            conn.execute("INSERT INTO posts VALUES(?,?,?,?,?,1,NULL)",(p["id"],week,p["key"],p.get("status","draft"),p["caption"]))
        if spec.get("slides"):
            conn.execute("INSERT INTO decks VALUES(?,?,?,?,?)",(spec.get("id"),week,spec.get("topic",""),json.dumps([x.get("layout") for x in spec["slides"]]),spec.get("caption","")))
        conn.execute("INSERT INTO weeks VALUES(?)",(week,))
    if root is not None and result["status"]=="draft":
        retire(root)
    post=plan["posts"][0]
    return dict(week=week,created=True,status=post.get("status"),findings=len(post.get("findings",[])),writing=plan["mode"],quality=plan["qa"],warnings=plan["warnings"],review="http://localhost:18787/")

def esc(value):
    return escape(str(value),quote=True)

def dashboard():
    with db() as conn:
        rows=conn.execute("SELECT * FROM posts ORDER BY week DESC,id").fetchall()
    parts=['<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Rajdeep · Weekly drafts</title><style>*{box-sizing:border-box}body{margin:0 auto;padding:32px 20px;max-width:1100px;background:#F0F4E4;color:#1E2542;font:16px/1.5 system-ui}h1{font-size:36px}article{display:grid;grid-template-columns:minmax(160px,32%) 1fr;gap:25px;padding:28px 0;border-top:1px solid #9CB68D}img{width:100%;height:auto}textarea{width:100%;min-height:190px;font:inherit;padding:12px}button,a{color:#355B21}button{padding:9px 16px;border:1px solid #77906a;border-radius:6px;background:#fff;cursor:pointer;margin:5px 4px 5px 0}small{font-family:monospace}h2{margin:3px 0}a{overflow-wrap:anywhere}@media(max-width:650px){article{grid-template-columns:1fr}img{max-width:320px}}</style><h1>Weekly LinkedIn drafts</h1>']
    if not rows:
        parts.append("<p>Your first batch will appear here when rendering finishes.</p>")
    last=None
    for r in rows:
        if r["week"]!=last:
            last=r["week"]
            plan=json.loads((OUT/last/"plan.json").read_text(encoding="utf-8"))
            parts.append("<h2>Week of "+esc(last)+"</h2><p>"+esc(plan["mode"])+" · "+esc(plan["qa"])+"</p>")
            if plan["warnings"]:
                parts.append("<p>"+esc(" ".join(plan["warnings"]))+"</p>")
        pid=r["id"]
        p=next(p for p in plan["posts"] if p["id"]==pid)
        base="/asset/"+pid+"/"
        more="".join(" · <a href=\""+base+"slide-%02d.png\">%d</a>"%(n,n) for n in range(2,p.get("slides",0)+1))
        parts.append(f'<article><div><img alt="{esc(p["title"])}" src="{base}slide.png"><a href="{base}slide.png" download>Download PNG</a> · <a href="{base}carousel.pdf" download>Carousel PDF</a>{more}</div><div><small>{esc(p["kind"])} · {esc(p["slot"])}</small><h2>{esc(p["title"])}</h2><p>{esc(r["status"].upper())} · revision {r["revision"]} · <a href="{esc(p["url"])}" rel="noreferrer">Check source</a></p><form method="post" action="/review"><input type="hidden" name="id" value="{pid}"><input type="hidden" name="csrf" value="{CSRF}"><input type="hidden" name="rev" value="{r["revision"]}"><textarea name="caption" aria-label="Caption">{esc(r["caption"])}</textarea><div>')
        if p.get("findings"):
            parts.append("<details open><summary>Critic: "+str(len(p["findings"]))+" item(s) to fix before approval</summary><ul>"+"".join("<li>"+esc(("slide "+str(f["slide"])+": ") if f.get("slide") else "")+esc(f["reason"])+"</li>" for f in p["findings"])+"</ul></details>")
        if r["status"]!="posted":
            for val,label in ([("edit","Save edit"),("approve","Approve"),("reject","Reject")] if r["status"]!="approved" else [("edit","Save edit"),("posted","Mark as posted"),("reject","Reject")]):
                parts.append(f'<button name="action" value="{val}">{label}</button>')
        parts.append("</div></form></div></article>")
    return "".join(parts)+"</html>"

class Handler(BaseHTTPRequestHandler):
    def send(self,code,body,mime):
        if isinstance(body,str):
            body=body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)
    def local(self):
        return self.headers.get("Host","") in {f"localhost:{PORT}",f"127.0.0.1:{PORT}"}
    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        path=urlsplit(self.path).path
        if path=="/":
            return self.send(200,dashboard(),"text/html; charset=utf-8")
        if path=="/health":
            return self.send(200,'{"status":"ok","service":"rajdeep-weekly"}',"application/json")
        match=re.fullmatch(r"/asset/(\d{4}-\d{2}-\d{2})-([123])/(slide\.png|slide-\d\d\.png|carousel\.pdf)",path)
        if match:
            week,num,name=match.groups()
            f=OUT/week/num/name
            if f.is_file():
                return self.send(200,f.read_bytes(),"image/png" if name.endswith(".png") else "application/pdf")
        self.send_error(404)
    def do_POST(self):
        if self.path=="/plan":
            if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+TOKEN):
                return self.send_error(403)
            try:
                return self.send(200,json.dumps(generate()),"application/json")
            except Exception as exc:
                import traceback
                traceback.print_exc()
                return self.send(500,json.dumps({"error":str(exc)[:350]}),"application/json")
        if not self.local() or self.path!="/review":
            return self.send_error(403)
        size=int(self.headers.get("Content-Length","0"))
        if not 0<size<=24000:
            return self.send_error(400)
        fields={k:v[0] for k,v in parse_qs(self.rfile.read(size).decode("utf-8")).items()}
        if not hmac.compare_digest(fields.get("csrf",""),CSRF):
            return self.send_error(403)
        pid,action,cap=fields.get("id",""),fields.get("action",""),fields.get("caption","").strip()
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row=conn.execute("SELECT * FROM posts WHERE id=?",(pid,)).fetchone()
            if not row or row["status"]=="posted" or str(row["revision"])!=fields.get("rev"):
                return self.send_error(409,"Refresh to see the latest version")
            if not cap or len(cap)>3000:
                return self.send_error(400,"Caption must be 1 to 3000 characters")
            if action!="edit" and cap!=row["caption"]:
                return self.send_error(409,"Save your edit and review it before approving")
            if action=="approve" and "[MY TAKE]" in cap.upper():
                return self.send_error(409,"Replace [MY TAKE] with your own words and save the edit first")
            if action=="posted" and row["status"]!="approved":
                return self.send_error(409,"Approve this revision before marking it posted")
            if action=="approve" and row["status"]=="needs_review":
                return self.send_error(409,"The critic found problems. Fix the spec in decks/queue and rebuild before approving")
            if action=="approve":
                spec_file=OUT/row["week"]/pid.rsplit("-",1)[1]/"spec.json"
                if spec_file.is_file():
                    found=[]
                    check_caption(dict(json.loads(spec_file.read_text(encoding="utf-8")),caption=cap),found)
                    found=[f for f in found if f["check"]!="my-take"]
                    if found:
                        return self.send_error(409,"Caption: "+found[0]["reason"][:180])
            status={"edit":"needs_review" if row["status"]=="needs_review" else "draft","approve":"approved","reject":"rejected","posted":"posted"}.get(action)
            if not status:
                return self.send_error(400)
            conn.execute("UPDATE posts SET status=?,caption=?,revision=revision+1,posted=? WHERE id=?",(status,cap,datetime.now(IST).isoformat() if status=="posted" else None,pid))
            folder=OUT/row["week"]/pid.rsplit("-",1)[1]
            plan=json.loads((folder.parent/"plan.json").read_text(encoding="utf-8"))
            source=next(p["url"] for p in plan["posts"] if p["id"]==pid)
            dest=folder/"caption.txt"
            tmp=dest.with_suffix(".tmp")
            tmp.write_text(cap+"\n\n"+source,encoding="utf-8")
            tmp.replace(dest)
        self.send_response(303)
        self.send_header("Location","/")
        self.end_headers()

if __name__=="__main__":
    ThreadingHTTPServer(("127.0.0.1",PORT),Handler).serve_forever()
