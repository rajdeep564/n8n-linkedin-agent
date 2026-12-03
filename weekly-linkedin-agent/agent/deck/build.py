"""Critique, render and export one DeckSpec. Nothing reaches the review queue unchecked."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from .draw import draw
from .rules import critique, finding

HERE = Path(__file__).resolve().parent
BUNDLE = Path(os.environ.get("USERPROFILE", "")) / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node"


def node_runtime():
    """Node with Playwright and pdf-lib, for layout measurement. Override with DECK_NODE / DECK_NODE_PATH."""
    exe = Path(os.environ.get("DECK_NODE", BUNDLE / "bin/node.exe"))
    modules = Path(os.environ.get("DECK_NODE_PATH", BUNDLE / "node_modules"))
    if exe.is_file() and (modules / "playwright").is_dir() and (modules / "pdf-lib").is_dir():
        return exe, modules
    return None


def build(spec, folder, history=(), root=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "spec.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    findings = critique(spec, history, root)
    result = {"id": spec.get("id"), "status": "needs_review", "findings": findings}
    if not findings:
        pages = folder / "pages"
        pages.mkdir(exist_ok=True)
        for n in range(1, len(spec["slides"]) + 1):
            (pages / f"{n:02}.html").write_text(draw(spec, n), encoding="utf-8")
        runtime = node_runtime()
        if runtime is None:
            findings.append(finding("layout-unmeasured", "Node with Playwright was not found, so text overlap and clipping were not checked. Set DECK_NODE and DECK_NODE_PATH."))
        else:
            exe, modules = runtime
            run = subprocess.run([str(exe), str(HERE / "export.cjs"), str(folder)], capture_output=True, text=True, timeout=300,
                                 env={**os.environ, "NODE_PATH": str(modules)},
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            result["export_log"] = (run.stdout + run.stderr)[-3000:]
            if run.returncode == 1:
                report = json.loads((folder / "layout-report.json").read_text(encoding="utf-8"))
                for n, r in report["slides"].items():
                    for e in r["errors"]:
                        findings.append(finding("layout-" + e["rule"], f"{e['element']}: {e['detail']}", int(n)))
            elif run.returncode:
                findings.append(finding("export-error", "Export crashed: " + result["export_log"][-300:]))
            if (folder / "slide-01.png").is_file():
                shutil.copyfile(folder / "slide-01.png", folder / "slide.png")
        (folder / "caption.txt").write_text(spec["caption"], encoding="utf-8")
    result["status"] = "draft" if not findings else "needs_review"
    (folder / "findings.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return result
