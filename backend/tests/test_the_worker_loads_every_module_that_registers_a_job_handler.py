"""The worker runs only the job kinds of the modules it imports (``worker.HANDLER_MODULES``): a module
that registers a handler (``@jobs.handler``) but is not imported there queues jobs nobody runs. Every
module of ``sqa_papers`` with a handler must add no kind the worker's own loading lacks."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import sqa_papers

ROOT = Path(sqa_papers.__file__).parent
REGISTERS = re.compile(r"^\s*@(?:jobs\.)?handler\(", re.M)


def _registering_modules() -> list[str]:
    out = []
    for path in sorted(ROOT.rglob("*.py")):
        if path.name != "jobs.py" or path.parent != ROOT:
            if REGISTERS.search(path.read_text(encoding="utf-8")):
                rel = path.relative_to(ROOT.parent).with_suffix("")
                out.append(".".join(rel.parts))
    return out


def test_the_worker_loads_every_module_that_registers_a_job_handler():
    modules = _registering_modules()
    assert "sqa_papers.writing.cited_quotes" in modules  # the scan finds handlers at all
    script = (
        "import importlib, json, sys\n"
        "from sqa_papers import jobs, worker\n"
        "loaded = set(worker.load_handlers())\n"
        "for m in sys.argv[1:]: importlib.import_module(m)\n"
        "print(json.dumps(sorted(set(jobs.handlers()) - loaded)))\n"
    )
    res = subprocess.run([sys.executable, "-c", script, *modules], capture_output=True, text=True, check=True)
    missing = res.stdout.strip().splitlines()[-1]
    assert missing == "[]", f"job kinds no worker runs (add the module to HANDLER_MODULES): {missing}"
