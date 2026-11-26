"""The prescan: read a new song's PDF once, at upload, and keep what was found.

Each homr engine reads the pages and its answer is saved as its own record
(page_geometry.py); RapidOCR reads the same pages into page_text.json (page_text.py).
An engine that cannot run is recorded as unavailable, and a page an engine or the OCR
fails on is recorded with its error; neither stops the rest of the run.

A geometry engine is a function from (PDF path, page numbers) to that engine's output:
{"repository", "commit", "dpi", "pages": [...], "failed_pages": [...]}; given a
`progress` keyword, it reports "page N of M" through it. The default engines are the
two homr engines, each run in its own venv (homr_geometry_eerovil.py,
homr_geometry_liebharc.py). The command runs in homr-venv, where RapidOCR is:

    python -m song_app.prescan <song folder> [--pages N ...]
"""
import argparse
import json
import os
import subprocess
import sys
from typing import Callable, Dict, List, Optional, Sequence

from . import page_geometry, page_text

GeometryEngine = Callable[[str, List[int]], Dict]
Progress = Callable[[str], None]


def default_engines() -> Dict[str, GeometryEngine]:
    """Eero's fork and liebharc's main, each read in its own process and venv."""
    from . import homr_geometry_eerovil, homr_geometry_liebharc
    return {homr_geometry_eerovil.NAME: homr_geometry_eerovil.read_geometry,
            homr_geometry_liebharc.NAME: homr_geometry_liebharc.read_geometry}


def song_pdf(song_dir: str) -> str:
    """The song's PDF, as its .song.json names it."""
    with open(os.path.join(song_dir, ".song.json"), encoding="utf-8") as f:
        song = json.load(f)
    return os.path.join(song_dir, song["sources"]["pdf"])


def pdf_page_count(pdf_path: str) -> int:
    """How many pages the PDF has (poppler's pdfinfo, beside pdftoppm)."""
    output = subprocess.run(["pdfinfo", pdf_path], check=True, capture_output=True,
                            text=True).stdout
    for line in output.splitlines():
        if line.startswith("Pages:"):
            return int(line.split()[1])
    raise ValueError(f"pdfinfo gave no page count for {pdf_path}")


def _error_text(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


def _read_geometry(song_dir: str, pdf: str, pages: List[int], name: str,
                   engine: GeometryEngine, progress: Optional[Progress] = None) -> Dict:
    try:
        if progress is None:
            raw = engine(pdf, pages)
        else:
            raw = engine(pdf, pages, progress=lambda line: progress(f"{name}: {line}"))
        record = page_geometry.build_record(name, raw)
    except Exception as error:
        record = page_geometry.unavailable_record(name, _error_text(error))
    page_geometry.save_page_geometry(song_dir, name, record)
    return {
        "available": record["available"],
        "error": record.get("error"),
        "pages": {page["page"]: {"staves": len(page["staves"]),
                                 "systems": len(page["systems"])}
                  for page in record["pages"]},
        "failed": [failure["page"] for failure in record["failed_pages"]],
    }


def _read_text(song_dir: str, pdf: str, pages: List[int], engine, render,
               progress: Optional[Progress] = None) -> Dict:
    boxes = []
    counts: Dict[int, int] = {}
    failed = []
    for count, page in enumerate(pages, start=1):
        if progress is not None:
            progress(f"text: page {count} of {len(pages)}")
        try:
            found = page_text.read_pages(pdf, [page], engine=engine, render=render)
        except Exception as error:
            failed.append({"page": page, "error": _error_text(error)})
            continue
        boxes.extend(found)
        counts[page] = len(found)
    path = page_text.save_page_text(song_dir, boxes)
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    record["failed_pages"] = failed
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return {"pages": counts, "failed": [failure["page"] for failure in failed]}


def run_prescan(song_dir: str, pages: Optional[Sequence[int]] = None,
                geometry_engines: Optional[Dict[str, GeometryEngine]] = None,
                text_engine=None, render=None,
                page_count: Optional[Callable[[str], int]] = None,
                progress: Optional[Progress] = None) -> Dict:
    """Read the song's pages with every geometry engine and the OCR; returns what was read.

    Without `geometry_engines`, the two homr engines (default_engines). With `progress`,
    each engine's and the OCR's running page count, as "<engine>: page N of M".
    """
    if not geometry_engines:
        geometry_engines = default_engines()
    pdf = song_pdf(song_dir)
    if pages is None:
        pages = range(1, (page_count or pdf_page_count)(pdf) + 1)
    pages = list(pages)
    summary = {"pdf": pdf, "pages": pages, "engines": {}}
    for name, engine in geometry_engines.items():
        summary["engines"][name] = _read_geometry(song_dir, pdf, pages, name, engine, progress)
    summary["text"] = _read_text(song_dir, pdf, pages, text_engine, render, progress)
    return summary


def main(argv: Optional[List[str]] = None, **run_options) -> int:
    """The command: prescan one song folder, printing a running page count."""
    parser = argparse.ArgumentParser(
        prog="python -m song_app.prescan",
        description="Read a song's PDF with both homr engines and RapidOCR; "
                    "save the records in the song folder.")
    parser.add_argument("song_dir", help="the song folder (holding .song.json)")
    parser.add_argument("--pages", type=int, nargs="+", help="page numbers (default: all)")
    args = parser.parse_args(argv)
    summary = run_prescan(args.song_dir, pages=args.pages,
                          progress=lambda line: print(line, flush=True), **run_options)
    for name, engine in summary["engines"].items():
        if engine["available"]:
            print(f"{name}: {len(engine['pages'])} page(s) read, "
                  f"{len(engine['failed'])} failed {engine['failed']}")
        else:
            print(f"{name}: unavailable: {engine['error']}")
    text = summary["text"]
    print(f"text: {len(text['pages'])} page(s) read, {len(text['failed'])} failed {text['failed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
