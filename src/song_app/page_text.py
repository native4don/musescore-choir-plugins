"""The page text record: every text box OCR finds on a song's pages, read once and saved.

Everything that needs the printed text (song information, the song map's labels,
provisional lyrics) reads this record instead of running OCR again. Positions are
fractions of the page, top-left based, the same measure the system bands use.

The OCR engine is a function from a page image to boxes. The default is RapidOCR
(PaddleOCR's models on onnxruntime), which runs on macOS, Linux and Windows;
another engine can stand in without changing anything that reads the record.
"""
import json
import os
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

RECORD_NAME = "page_text.json"
DPI = 300

# (text, confidence, top, bottom, left, right), positions as fractions of the page.
EngineBox = Tuple[str, float, float, float, float, float]
Engine = Callable[[str], List[EngineBox]]
Render = Callable[[str, int, str], str]


@dataclass(frozen=True)
class TextBox:
    page: int
    top: float
    bottom: float
    left: float
    right: float
    conf: float
    text: str


def render_page(pdf_path: str, page: int, workdir: str) -> str:
    """One page of the PDF as a PNG in `workdir` (poppler's pdftoppm)."""
    stem = os.path.join(workdir, f"page-{page:03d}")
    subprocess.run(
        ["pdftoppm", "-r", str(DPI), "-f", str(page), "-l", str(page),
         "-png", "-singlefile", pdf_path, stem],
        check=True, capture_output=True,
    )
    return stem + ".png"


_rapidocr = None


def _default_rapidocr() -> Callable[[str], Any]:
    """One RapidOCR reader for the process; imported here so nothing else needs it."""
    global _rapidocr
    if _rapidocr is None:
        from rapidocr import RapidOCR
        _rapidocr = RapidOCR()
    return _rapidocr


def rapidocr_engine(image_path: str, ocr: Optional[Callable[[str], Any]] = None) -> List[EngineBox]:
    """RapidOCR's text lines: corner points in pixels, turned into fractions of the page."""
    result = (ocr or _default_rapidocr())(image_path)
    if result.boxes is None:
        return []
    height, width = result.img.shape[:2]
    found: List[EngineBox] = []
    for corners, text, score in zip(result.boxes, result.txts, result.scores):
        xs = [float(point[0]) for point in corners]
        ys = [float(point[1]) for point in corners]
        found.append((text, float(score), min(ys) / height, max(ys) / height,
                      min(xs) / width, max(xs) / width))
    return found


DEFAULT_ENGINE: Engine = rapidocr_engine
DEFAULT_ENGINE_NAME = "rapidocr"


def read_pages(pdf_path: str, pages: Sequence[int], engine: Optional[Engine] = None,
               render: Optional[Render] = None) -> List[TextBox]:
    """Every text box on the given pages, in page order, each carrying its page number."""
    engine = engine or DEFAULT_ENGINE
    render = render or render_page
    boxes: List[TextBox] = []
    with tempfile.TemporaryDirectory(prefix="page-text-") as workdir:
        for page in pages:
            for text, conf, top, bottom, left, right in engine(render(pdf_path, page, workdir)):
                boxes.append(TextBox(page=page, top=top, bottom=bottom, left=left,
                                     right=right, conf=conf, text=text))
    return boxes


def save_page_text(song_dir: str, boxes: List[TextBox], engine_name: str = DEFAULT_ENGINE_NAME) -> str:
    """Write the record into the song folder; returns its path."""
    path = os.path.join(song_dir, RECORD_NAME)
    record = {"engine": engine_name, "boxes": [asdict(b) for b in boxes]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return path


def load_page_text(song_dir: str) -> Optional[Dict]:
    """The record as `{"engine": name, "boxes": [TextBox]}`, or None when there is none."""
    path = os.path.join(song_dir, RECORD_NAME)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    return {"engine": record.get("engine", ""),
            "boxes": [TextBox(**b) for b in record.get("boxes", [])]}
