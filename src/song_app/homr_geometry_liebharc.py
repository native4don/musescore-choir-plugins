"""liebharc's homr (liebharc/homr main) as a prescan geometry engine.

Two sides in one file. On the app side, read_geometry(pdf, pages, progress) runs this
file as a script with homr-upstream-venv's python (geometry_process.py), so the app
never imports homr. Inside homr-upstream-venv, the script reads each page without
reading any music, as probe_geometry_liebharc.py did: the staves (after the
horizontal model joins pieces of one staff), the staff-relation model's label for
each pair of neighboring staves with all three probabilities, the systems it forms,
which staves it merges as grand staves, and whether each system is certain.

homr is installed editable from Community/Aaron/homr-upstream (under git), so the
commit is that working copy's HEAD; without git, the hash in homr's version
(0.7.1.post97+d303535). Positions are fractions of the page, top-left based. A page
that fails is recorded with its error and the run goes on.

Script usage (homr-upstream-venv): homr_geometry_liebharc.py <pdf> <output.json> <page>...
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
from typing import Callable, Dict, List, Optional, Sequence

NAME = "liebharc"
REPOSITORY = "liebharc/homr"
PYTHON_ENV = "PRESCAN_LIEBHARC_PYTHON"
DPI = 200

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: homr-upstream-venv beside the working copy, in Community/Aaron.
DEFAULT_PYTHON = os.path.join(os.path.dirname(_REPO_ROOT), "homr-upstream-venv", "bin", "python")

_VERSION_HASH = re.compile(r"\+g?([0-9a-f]{7,40})$")


def venv_python() -> str:
    """The python of liebharc's venv: PRESCAN_LIEBHARC_PYTHON, else homr-upstream-venv."""
    return os.getenv(PYTHON_ENV) or DEFAULT_PYTHON


def read_geometry(pdf_path: str, pages: Sequence[int],
                  progress: Optional[Callable[[str], None]] = None) -> Dict:
    """liebharc's output for the pages, read in its own process (app side)."""
    from . import geometry_process
    return geometry_process.run_worker(venv_python(), __file__, pdf_path, list(pages), progress)


def commit_from_version(version: str) -> Optional[str]:
    """The hash at the end of a version like 0.7.1.post97+d303535, or None."""
    match = _VERSION_HASH.search(version or "")
    return match.group(1) if match else None


def commit_from_git(source_dir: str) -> Optional[str]:
    """HEAD of the git working copy at `source_dir` (its own top, not a parent's), or None."""
    if not os.path.isdir(source_dir):
        return None
    try:
        top = subprocess.run(["git", "-C", source_dir, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True)
        if top.returncode != 0 or (os.path.realpath(top.stdout.strip())
                                   != os.path.realpath(source_dir)):
            return None
        head = subprocess.run(["git", "-C", source_dir, "rev-parse", "HEAD"],
                              capture_output=True, text=True)
    except OSError:
        return None
    if head.returncode != 0:
        return None
    return head.stdout.strip() or None


def source_commit(source_dir: str, version: str) -> Optional[str]:
    """The commit homr was installed from: git first, then the hash in its version."""
    return commit_from_git(source_dir) or commit_from_version(version)


# Inside homr-upstream-venv

def _installed_commit() -> Optional[str]:
    from importlib import metadata

    import homr
    source_dir = os.path.dirname(os.path.dirname(os.path.abspath(homr.__file__)))
    try:
        version = metadata.version("homr")
    except metadata.PackageNotFoundError:
        version = ""
    return source_commit(source_dir, version)


def render(pdf_path, page, workdir):
    stem = os.path.join(workdir, f"page-{page:03d}")
    subprocess.run(
        ["pdftoppm", "-r", str(DPI), "-f", str(page), "-l", str(page),
         "-png", "-singlefile", pdf_path, stem],
        check=True, capture_output=True,
    )
    return stem + ".png"


def box(staff, height, width):
    return {
        "top": float(staff.min_y) / height,
        "bottom": float(staff.max_y) / height,
        "left": float(staff.min_x) / width,
        "right": float(staff.max_x) / width,
    }


def staves_inside(merged, staffs):
    """Indexes of the page's staves whose middle lies inside a (possibly merged) staff."""
    found = []
    for index, staff in enumerate(staffs):
        middle = (staff.min_y + staff.max_y) / 2
        if merged.min_y <= middle <= merged.max_y:
            found.append(index)
    return found


def read_page(image_path):
    from types import SimpleNamespace

    from homr import staff_relations
    from homr.main import detect_single_staffs
    from homr.onnx_providers import coreml_available, cuda_available, rocm_available

    segnet_use_gpu = cuda_available() or rocm_available() or coreml_available()
    config = SimpleNamespace(enable_debug=False, enable_cache=False,
                             segnet_use_gpu=segnet_use_gpu)
    single = detect_single_staffs(image_path, config)
    height, width = single.predictions.staff.shape[:2]
    staffs = staff_relations.join_pieces_with_model(single.predictions, single.staffs)
    pairs, crops = staff_relations.page_inputs(single.predictions, staffs)
    probabilities = staff_relations.get_model().predict(crops) if len(pairs) else []
    systems = staff_relations.group_staffs(staffs, pairs, probabilities)

    record_pairs = []
    for (i, j), p in zip(pairs, probabilities):
        record_pairs.append({
            "upper": int(i),
            "lower": int(j),
            "label": staff_relations.CLASSES[int(p.argmax())],
            "probabilities": {
                name: float(value) for name, value in zip(staff_relations.CLASSES, p)
            },
        })

    record_systems = []
    for system in systems:
        members = []
        grand_staves = []
        for staff in system.staffs:
            inside = staves_inside(staff, staffs)
            members.extend(inside)
            if getattr(staff, "is_grandstaff", False):
                grand_staves.append(inside)
        record_systems.append({
            "staves": sorted(set(members)),
            "grand_staves": grand_staves,
            "certain": getattr(system, "certain", None),
        })

    return {
        "width": int(width),
        "height": int(height),
        "staves": [dict(index=i, **box(s, height, width)) for i, s in enumerate(staffs)],
        "pairs": record_pairs,
        "systems": record_systems,
    }


def main(argv: List[str]) -> int:
    pdf_path, output_path = argv[0], argv[1]
    pages = [int(page) for page in argv[2:]]
    record = {"engine": "homr", "repository": REPOSITORY, "commit": _installed_commit(),
              "dpi": DPI, "pages": [], "failed_pages": []}
    with tempfile.TemporaryDirectory(prefix="prescan-liebharc-") as workdir:
        for count, page in enumerate(pages, start=1):
            print(f"page {count} of {len(pages)}", file=sys.stderr, flush=True)
            try:
                found = read_page(render(pdf_path, page, workdir))
            except Exception as error:
                record["failed_pages"].append({"page": page, "error": repr(error),
                                               "traceback": traceback.format_exc()})
                continue
            found["page"] = page
            record["pages"].append(found)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    return 0


if __name__ == "__main__":
    # Run as a script, this file's folder (the app's modules) is first on sys.path;
    # take it off so nothing there shadows a module homr or its libraries import.
    _here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _here]
    sys.exit(main(sys.argv[1:]))
