from html import escape
import os
from pathlib import Path
import re
import subprocess
import tempfile

FONTS = Path(__file__).parent.resolve() / "fonts"
EDGE = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
TREE = """<svg aria-hidden="true" width="470" height="315" viewBox="0 0 470 315"><g fill="none" stroke="#5C4638" stroke-width="15" stroke-linecap="round"><path d="M245 310 Q250 198 132 138 M245 294 Q239 165 351 100 M239 222 Q201 168 201 61"/></g><path fill="#70A048" d="M205 138Q142 91 201 15Q254 82 205 138Z"/><path fill="#9CC470" d="M152 170Q57 164 38 73Q145 80 152 170Z"/><path fill="#70A048" d="M301 158Q311 51 433 43Q406 155 301 158Z"/><g font-family="monospace" font-size="26" fill="#1E2542"><text x="82" y="127">{ }</text><text x="345" y="105">&lt;/&gt;</text></g><path d="M34 296a14 14 0 0 1 28 0Z" fill="#B4513A" stroke="#1E2542" stroke-width="3"/><circle cx="33" cy="293" r="5" fill="#1E2542"/><path d="M50 282l-4 13" stroke="#1E2542" stroke-width="3"/></svg>"""

def card(post, detail=False):
    examples={
        "Provider adapters": "Swap the adapter in a test. Can the caller still read the same result?",
        "Webhook retries": "Replay the same event ID twice. Check whether the ledger shows a single credit.",
        "Live dashboards": "Change a job from pending to ready. Watch which part of the dashboard updates.",
        "Dependency injection": "Make the test provider return an empty result. Check exactly how the controller responds.",
        "Background jobs": "Close the tab during processing. Reopen it and look up the same job ID.",
        "Response caching": "Request two accounts in sequence. Check that each cache key points to its own response.",
        "React form state": "Change the filter twice. Does the list still reflect the current input?",
        "API validation": "Submit an empty required field. Check that the service never receives the invalid value.",
        "Citations in retrieval": "Open the cited passage. Can you underline the sentence that supports the answer?",
        "Import review": "Two suppliers have similar names. Put both suggestions beside the original spreadsheet cell.",
        "Audit history": "Change an approved value. Can a reviewer reconstruct the old value and the edit?",
        "Sync conflicts": "One system changes an amount while another edits its label. Decide how to merge those fields.",
        "Cache fallback": "Disconnect the cache. Can the reader tell when the displayed value was last refreshed?",
        "Event naming": "Send the same status event twice. Check which dashboard field changes.",
        "Tool permissions": "List each task and its required action. Remove a tool and replay the task.",
        "Document templates": "Change one customer field. Check the surrounding approved wording still matches the template."
    }
    lines = post["lines"] if not detail else ["Try a", "small test"]
    body = post["fact"] if not detail else examples.get(post["key"],"Pick one change in the linked release. Run your smallest affected test before and after upgrading.")
    tags = post["pills"] if not detail else ["Arrange","Observe"]
    terminal = "~/rajdeep $ "+{"concept":"explain","comparison":"compare","steps":"trace"}[post["layout"]]
    footer, bubble = "// grow from the root node", "Nice branches."
    visible = " ".join([*lines,body,*tags,terminal,footer,bubble])
    if len(re.findall(r"[\w]+(?:['’-][\w]+)*",visible))>40:
        raise ValueError("Slide exceeds 40 words")
    pills="".join(f'<span><i>{["◇","⌁","↗"][i%3]}</i> {escape(tag)}</span>' for i,tag in enumerate(tags))
    return f'<article class="{post["layout"]}"><header>{escape(terminal)}</header><h1>{escape(lines[0])}<br><em>{escape(lines[1])}</em></h1><p>{escape(body)}</p><section>{pills}</section><aside>{TREE}<small>{bubble}</small></aside><footer>{footer}</footer></article>'

def page(cards):
    faces="".join(f"@font-face{{font-family:{n};src:url('{(FONTS/f).as_uri()}');font-weight:100 900}}" for n,f in [("Space","SpaceGrotesk.ttf"),("Inter","Inter.ttf"),("Mono","JetBrainsMono.ttf")])
    css="""*{box-sizing:border-box}body{margin:0;background:#F0F4E4;color:#1E2542}article{position:relative;width:1080px;height:1350px;padding:70px 74px 0;background:#F0F4E4;overflow:hidden;break-after:page}article:last-child{break-after:auto}header,footer,span,small{font-family:Mono,monospace}header{font-size:28px;color:#3F6B25;padding-bottom:25px;border-bottom:2px solid #3F6B25}h1{font:700 88px/1.08 Space,Arial;letter-spacing:-4px;margin:78px 0 32px}em,i{font-style:normal;color:#3F6B25}p{font:400 39px/1.4 Inter,Arial;margin:0;max-width:910px}section{display:flex;gap:16px;flex-wrap:wrap;margin-top:52px}span{display:block;border:2.5px solid #3F6B25;border-radius:60px;padding:15px 25px;font-size:30px}.comparison section span{border-radius:18px;min-width:280px;padding:30px}.steps section{flex-direction:column;align-items:flex-start;gap:10px}.steps section span{font-size:26px;padding:9px 23px}aside{position:absolute;bottom:136px;right:100px;width:480px;height:310px}small{position:absolute;left:0;bottom:43px;background:#D4E4C0;border-radius:16px;padding:9px;font-size:19px;color:#3F6B25}footer{position:absolute;bottom:0;left:0;width:100%;height:136px;background:#E4D8B8;border-top:1px solid #5C4638;padding:55px 74px;color:#5C4638;font-size:25px}@page{size:1080px 1350px;margin:0}@media print{*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}"""
    return '<!doctype html><meta charset="utf-8"><style>'+faces+css+'</style>'+''.join(cards)

def render(post, folder):
    folder.mkdir(parents=True,exist_ok=True)
    first=card(post)
    png,pdf=folder/"slide.png",folder/"carousel.pdf"
    slide,carousel=folder/"slide.html",folder/"carousel.html"
    slide.write_text(page([first]),encoding="utf-8")
    carousel.write_text(page([first,card(post,True)]),encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="weekly-edge-",ignore_cleanup_errors=True) as profile:
        args=[str(EDGE),"--headless","--disable-gpu","--disable-extensions","--disable-background-networking","--disable-crash-reporter","--no-first-run","--no-sandbox" if os.name!="nt" else "--no-default-browser-check","--hide-scrollbars","--force-device-scale-factor=1","--window-size=1080,1350","--virtual-time-budget=2500","--user-data-dir="+profile]
        for flag, path, src in [("--screenshot=",png,slide),("--print-to-pdf=",pdf,carousel)]:
            subprocess.run(args+["--no-pdf-header-footer",flag+str(path),src.as_uri()],check=True,timeout=70,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
            if path.stat().st_size<5000:
                raise ValueError("Incomplete render")
