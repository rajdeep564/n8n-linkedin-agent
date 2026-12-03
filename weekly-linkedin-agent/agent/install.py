"""Install the local review helper and the single named n8n workflow on Windows."""
from pathlib import Path
import json
import os
import secrets
import subprocess as sp
import sys
import time
from urllib.request import Request, urlopen

APP=Path(__file__).resolve().parent
STATE=Path(os.environ["LOCALAPPDATA"])/"RajdeepLinkedInAgent"
STATE.mkdir(exist_ok=True)
KEY=STATE/"schedule.key"
WF="RjWeekContent01"
CRED="RjWeekLocal01"
DOCKER="docker"

def call(*args, data=None, capture=False):
    return sp.run([DOCKER,*args],input=data,check=True,stdout=sp.PIPE if capture else None)

def start():
    if not KEY.exists():
        with KEY.open("x",encoding="utf-8") as f:
            f.write(secrets.token_urlsafe(40))
    try:
        live=json.load(urlopen("http://127.0.0.1:18787/health",timeout=2)).get("service")=="rajdeep-weekly"
    except OSError:
        live=False
    if not live:
        with (STATE/"review.log").open("ab") as log:
            sp.Popen([sys.executable,"-u",str(APP/"server.py")],stdin=sp.DEVNULL,stdout=log,stderr=log,
                     creationflags=sp.CREATE_NO_WINDOW|sp.CREATE_NEW_PROCESS_GROUP)
        for _ in range(15):
            time.sleep(1)
            try:
                if json.load(urlopen("http://127.0.0.1:18787/health",timeout=2)).get("service")=="rajdeep-weekly":
                    live=True
                    break
            except OSError:
                pass
        if not live:
            raise RuntimeError("Review helper failed to start, see review.log")
    # Start at user sign-in without a console, using the same Python installation.
    startup=Path(os.environ["APPDATA"])/"Microsoft/Windows/Start Menu/Programs/Startup/Rajdeep Weekly LinkedIn.vbs"
    boot=STATE/"start.cmd"
    boot.write_text('@echo off\r\n"'+sys.executable+'" "'+str(APP/"server.py")+'" >> "'+str(STATE/"review.log")+'" 2>&1\r\n',encoding="utf-8")
    startup.write_text('CreateObject("WScript.Shell").Run Chr(34) & "'+str(boot)+'" & Chr(34), 0, False\r\n',encoding="utf-8")
    print("Local review ready; sign-in start installed.")

def install():
    existing=call("exec","n8n","n8n","list:workflow",capture=True).stdout.decode()
    if WF+"|" in existing:
        raise RuntimeError("Weekly workflow already exists; skipping import to preserve edits")
    if not KEY.exists():
        raise RuntimeError("Start the local service first")
    token=KEY.read_text(encoding="utf-8").strip()
    creds=[dict(id=CRED,name="Rajdeep local draft service",type="httpHeaderAuth",data=dict(name="Authorization",value="Bearer "+token))]
    # Send via stdin with a mode-0600 container temp file; never pass the secret in command arguments.
    remote="/tmp/rajdeep-weekly-"+secrets.token_hex(8)
    try:
        call("exec","-i","n8n","sh","-c",'umask 077; cat > "$1"',"_",remote,data=json.dumps(creds).encode())
        call("exec","n8n","n8n","import:credentials","--input="+remote)
    finally:
        call("exec","n8n","rm","-f",remote)
    try:
        wf=json.loads((APP.parent/"weekly-drafts.json").read_text(encoding="utf-8"))
        call("exec","-i","n8n","sh","-c",'umask 077; cat > "$1"',"_",remote,data=json.dumps([wf],ensure_ascii=False).encode())
        call("exec","n8n","n8n","import:workflow","--input="+remote)
    finally:
        call("exec","n8n","rm","-f",remote)

def refresh_templates():
    # The single-card template batches this re-rendered were replaced by checked carousels (agent/deck).
    # To redo a week: queue a spec in decks/queue/, delete that week's row from the weeks table, then run.
    raise SystemExit("refresh is retired: carousels are rebuilt from decks/queue. See decks/README.md")

def restart():
    if json.load(urlopen("http://127.0.0.1:18787/health",timeout=2)).get("service")!="rajdeep-weekly":
        raise RuntimeError("Expected review service missing")
    import re
    snapshot=sp.check_output(["netstat","-ano","-p","tcp"],text=True,encoding="utf-8",errors="replace")
    pid=re.search(r"TCP\s+127\.0\.0\.1:18787\s+0\.0\.0\.0:0\s+LISTENING\s+(\d+)",snapshot)
    if not pid:
        raise RuntimeError("Cannot identify review process")
    sp.run(["taskkill","/pid",pid[1],"/f"],check=True)
    start()

if __name__=="__main__":
    if sys.argv[1]=="start":
        start()
    elif sys.argv[1]=="import":
        install()
    elif sys.argv[1]=="run":
        call("exec","-e","N8N_RUNNERS_BROKER_PORT=5699","n8n","n8n","execute","--id="+WF)
    elif sys.argv[1]=="refresh":
        refresh_templates()
    elif sys.argv[1]=="restart":
        restart()
