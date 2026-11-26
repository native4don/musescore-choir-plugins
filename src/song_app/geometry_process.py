"""Running a homr geometry engine as its own process, with its own venv's python.

homr is not in the app's environment, and the two homr engines need different venvs
(Eero's fork in homr-venv, liebharc's main in homr-upstream-venv). So each engine
module is run as a script by its venv's python: it is given the PDF, a file to write
its output to, and the page numbers, and it prints "page N of M" as it goes.

What this module is responsible for is the boundary: a venv that is not there is
EngineUnavailable (the prescan records the engine as unavailable, not a failed run);
a worker that dies or writes nothing is EngineFailed, carrying the end of what it
printed; the page count, and nothing else the worker prints, reaches `progress`.
"""
import collections
import json
import os
import re
import subprocess
import tempfile
import threading
from typing import Callable, Dict, List, Optional, Sequence

Progress = Callable[[str], None]

#: A wedged-process guard, not a budget: the same 600 s a page that omr.py allows.
TIMEOUT_PER_PAGE = 600

#: How much of the worker's output an error carries; the line that explains it is last.
TAIL_LINES = 20

PAGE_COUNT = re.compile(r"^page \d+ of \d+$")


class EngineUnavailable(RuntimeError):
    """The engine's venv python is not there, so the engine cannot run at all."""


class EngineFailed(RuntimeError):
    """The engine's worker ran but died, timed out, or wrote no output."""


def run_worker(python: str, script: str, pdf_path: str, pages: Sequence[int],
               progress: Optional[Progress] = None,
               timeout_per_page: int = TIMEOUT_PER_PAGE) -> Dict:
    """Run `script` with `python` on the pages; returns the JSON the worker wrote."""
    if not os.access(python, os.X_OK):
        raise EngineUnavailable(f"no venv python at {python}")
    pages: List[int] = [int(page) for page in pages]
    script = os.path.abspath(script)
    with tempfile.TemporaryDirectory(prefix="geometry-engine-") as workdir:
        output = os.path.join(workdir, "geometry.json")
        command = [python, script, pdf_path, output] + [str(page) for page in pages]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, bufsize=1)
        timed_out = threading.Event()

        def kill():
            timed_out.set()
            process.kill()

        timer = threading.Timer(timeout_per_page * max(len(pages), 1), kill)
        timer.start()
        tail = collections.deque(maxlen=TAIL_LINES)
        try:
            for line in process.stdout:
                line = line.rstrip("\n")
                tail.append(line)
                if progress is not None and PAGE_COUNT.match(line.strip()):
                    progress(line.strip())
            code = process.wait()
        finally:
            timer.cancel()
            process.stdout.close()
        name = os.path.basename(script)
        if timed_out.is_set():
            raise EngineFailed(f"{name} timed out after {timeout_per_page} s a page:\n"
                               + "\n".join(tail))
        if code != 0:
            raise EngineFailed(f"{name} exited {code}:\n" + "\n".join(tail))
        if not os.path.exists(output):
            raise EngineFailed(f"{name} wrote no output:\n" + "\n".join(tail))
        with open(output, encoding="utf-8") as f:
            return json.load(f)
