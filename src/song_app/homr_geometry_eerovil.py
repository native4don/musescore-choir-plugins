"""Eero's homr fork (eerovil/homr) as a prescan geometry engine.

Two sides in one file. On the app side, read_geometry(pdf, pages, progress) runs this
file as a script with homr-venv's python (geometry_process.py), so the app never
imports homr. Inside homr-venv, the script reads each page without reading any
music, as probe_geometry_eerovil.py did: the staves and barlines (the system finder's
steps), the clef and key areas, homr's staff groups after its brace/bracket and
shared-barline joining, which of the four joining tests fire for each pair of
neighboring staves, the voltas above each staff, and the system finder's bands.

The output names the fork's commit, read from the install's direct_url.json.
Positions are fractions of the page, top-left based. A page that fails is recorded
with its error and the run goes on.

Script usage (homr-venv): homr_geometry_eerovil.py <pdf> <output.json> <page>...
"""
import json
import os
import sys
import tempfile
import traceback
from typing import Callable, Dict, List, Optional, Sequence

NAME = "eerovil"
REPOSITORY = "eerovil/homr"
PYTHON_ENV = "PRESCAN_EEROVIL_PYTHON"

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: homr-venv beside the working copy, in Community/Aaron.
DEFAULT_PYTHON = os.path.join(os.path.dirname(_REPO_ROOT), "homr-venv", "bin", "python")


def venv_python() -> str:
    """The python of the venv holding the fork: PRESCAN_EEROVIL_PYTHON, else homr-venv."""
    return os.getenv(PYTHON_ENV) or DEFAULT_PYTHON


def read_geometry(pdf_path: str, pages: Sequence[int],
                  progress: Optional[Callable[[str], None]] = None) -> Dict:
    """The fork's output for the pages, read in its own process (app side)."""
    from . import geometry_process
    return geometry_process.run_worker(venv_python(), __file__, pdf_path, list(pages), progress)


def commit_from_direct_url(text: str) -> Optional[str]:
    """The commit pip recorded for an install from git; None for any other install."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return (data.get("vcs_info") or {}).get("commit_id")


# Inside homr-venv

def _installed_commit() -> Optional[str]:
    from importlib import metadata
    try:
        return commit_from_direct_url(metadata.distribution("homr").read_text("direct_url.json")
                                      or "")
    except metadata.PackageNotFoundError:
        return None


def staff_box(staff, height, width):
    return {
        "top": float(staff.min_y) / height,
        "bottom": float(staff.max_y) / height,
        "left": float(staff.min_x) / width,
        "right": float(staff.max_x) / width,
    }


def rotated_box(symbol, height, width):
    cx, cy = symbol.center
    w, h = symbol.size
    return {
        "top": float(cy - h / 2) / height,
        "bottom": float(cy + h / 2) / height,
        "left": float(cx - w / 2) / width,
        "right": float(cx + w / 2) / width,
    }


def originals_of(staff, staffs):
    """Indexes of the page's staves inside a group member (a grand staff holds two)."""
    merged_from = getattr(staff, "merged_from", None)
    if merged_from:
        found = []
        for part in merged_from:
            found.extend(originals_of(part, staffs))
        return found
    for index, original in enumerate(staffs):
        if original is staff:
            return [index]
    middle = (staff.min_y + staff.max_y) / 2
    return [i for i, s in enumerate(staffs) if s.min_y <= middle <= s.max_y]


def read_page(image):
    import cv2
    import numpy as np

    from homr import color_adjust
    from homr.bar_line_detection import detect_bar_lines
    from homr.bounding_boxes import create_rotated_bounding_boxes
    from homr.brace_dot_detection import (
        _filter_for_tall_elements,
        _get_connections_beside_the_staves,
        _get_connections_between_staffs_at_bar_lines,
        _get_connections_between_staffs_at_clefs,
        _get_connections_between_staffs_at_lines,
        _trim_symbol_to_core_span,
        find_braces_brackets_and_grand_staff_lines,
        join_rows_sharing_bar_lines,
        prepare_brace_dot_image,
        record_bar_lines,
    )
    from homr.debug import Debug
    from homr.image_prediction import get_predictions, predict_symbols
    from homr.noise_filtering import filter_predictions
    from homr.note_detection import add_notes_to_staffs, combine_noteheads_with_stems
    from homr.resize import resize_image
    from homr.staff_detection import break_wide_fragments, detect_staff, make_lines_stronger
    from homr.system_finder import bands_for_page
    from homr.volta_brackets import brackets_above

    image = resize_image(image)
    preprocessed = color_adjust.apply_clahe(image)
    predictions = get_predictions(image, preprocessed, "prescan-page", False, False)
    debug = Debug(predictions.original, "prescan-page", False)
    predictions = filter_predictions(predictions, debug)
    predictions.staff = make_lines_stronger(predictions.staff, (1, 2))
    symbols = predict_symbols(debug, predictions)
    symbols.staff_fragments = break_wide_fragments(symbols.staff_fragments)

    noteheads_with_stems = combine_noteheads_with_stems(symbols.noteheads, symbols.stems_rest)
    if not noteheads_with_stems:
        raise ValueError("No noteheads found")
    average_notehead_height = float(np.median(
        [float(note.notehead.size[1]) for note in noteheads_with_stems]))
    all_noteheads = [note.notehead for note in noteheads_with_stems]
    all_stems = [note.stem for note in noteheads_with_stems if note.stem is not None]
    bar_lines_or_rests = [
        line for line in symbols.bar_lines
        if not line.is_overlapping_with_any(all_noteheads)
        and not line.is_overlapping_with_any(all_stems)
    ]
    bar_line_boxes = detect_bar_lines(bar_lines_or_rests, average_notehead_height)
    staffs = detect_staff(debug, predictions.staff, symbols.staff_fragments,
                          symbols.clefs_keys, bar_line_boxes)
    record_bar_lines(staffs, bar_line_boxes)
    brace_dot_img = prepare_brace_dot_image(predictions.symbols, predictions.staff)
    brace_dot = create_rotated_bounding_boxes(brace_dot_img, skip_merging=True,
                                              max_size=(100, -1))
    add_notes_to_staffs(staffs, noteheads_with_stems, predictions.symbols, predictions.notehead)
    groups = find_braces_brackets_and_grand_staff_lines(debug, staffs, brace_dot)
    groups = join_rows_sharing_bar_lines(groups)

    height, width = predictions.staff.shape[:2]
    staves = [staff_box(s, height, width) for s in staffs]
    bar_lines = [rotated_box(b, height, width) for b in bar_line_boxes]

    marks = [_trim_symbol_to_core_span(s) for s in brace_dot]
    marks = _filter_for_tall_elements(marks, staffs)
    joins = []
    for i in range(len(staffs) - 1):
        a, b = staffs[i], staffs[i + 1]
        joins.append({
            "upper": i,
            "lower": i + 1,
            "at_bar_lines": len(_get_connections_between_staffs_at_bar_lines(a, b, marks)),
            "at_clefs": len(_get_connections_between_staffs_at_clefs(a, b, marks)),
            "at_lines": len(_get_connections_between_staffs_at_lines(a, b, marks)),
            "beside_bracket": len(_get_connections_beside_the_staves(a, b, marks)),
        })

    record_groups = []
    for group in groups:
        members, grand_staves = [], []
        for staff in group.staffs:
            inside = originals_of(staff, staffs)
            members.extend(inside)
            if getattr(staff, "is_grandstaff", False):
                grand_staves.append(sorted(inside))
        record_groups.append({
            "staves": sorted(set(members)),
            "grand_staves": grand_staves,
            "connections": len(group.connections),
        })

    clef_areas = [[] for _ in staffs]
    for symbol in symbols.clefs_keys:
        cy = symbol.center[1]
        for index, staff in enumerate(staffs):
            if staff.min_y <= cy <= staff.max_y:
                clef_areas[index].append(rotated_box(symbol, height, width))
                break
    attached_clefs = [len(s.get_clefs()) for s in staffs]

    gray = predictions.preprocessed
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    voltas = []
    for index, staff in enumerate(staffs):
        ceiling = float(staffs[index - 1].max_y) if index > 0 else 0.0
        voltas.append([
            {"left": v.left / width, "right": v.right / width, "y": v.y / height,
             "right_hook": bool(v.right_hook)}
            for v in brackets_above(gray, staff, ceiling)
        ])

    bands = bands_for_page(0, staves, bar_lines)
    return {
        "width": int(width),
        "height": int(height),
        "staves": [dict(index=i, clef_areas=clef_areas[i], attached_clefs=attached_clefs[i],
                        voltas=voltas[i], **box) for i, box in enumerate(staves)],
        "bar_lines": bar_lines,
        "joins": joins,
        "groups": record_groups,
        "bands": [{"top": b.top, "bottom": b.bottom} for b in bands],
    }


def main(argv: List[str]) -> int:
    from homr.system_finder import FIND_DPI, _render_pdf_page

    pdf_path, output_path = argv[0], argv[1]
    pages = [int(page) for page in argv[2:]]
    record = {"engine": "homr", "repository": REPOSITORY, "commit": _installed_commit(),
              "dpi": FIND_DPI, "pages": [], "failed_pages": []}
    with tempfile.TemporaryDirectory(prefix="prescan-eerovil-") as workdir:
        for count, page in enumerate(pages, start=1):
            print(f"page {count} of {len(pages)}", file=sys.stderr, flush=True)
            try:
                found = read_page(_render_pdf_page(pdf_path, page, FIND_DPI, workdir))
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
