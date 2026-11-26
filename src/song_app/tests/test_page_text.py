"""The page text record: every text box OCR finds on a song's pages, saved once.

The page render and RapidOCR itself are replaced by fakes, so these run on any
machine without the OCR models.
"""
import numpy as np

from src.song_app import page_text
from src.song_app.page_text import TextBox


def fake_render(pdf_path, page, workdir):
    return f"{workdir}/page-{page}.png"


def fake_engine(image_path):
    if image_path.endswith("page-1.png"):
        return [("Refrain", 1.0, 0.151, 0.161, 0.20, 0.30),
                ("si - lence", 1.0, 0.237, 0.247, 0.36, 0.44)]
    return [("Verses (Solo or Section)", 1.0, 0.057, 0.067, 0.20, 0.45)]


class FakeRapidOCRResult:
    """What RapidOCR returns: the image, corner points in pixels, texts and scores."""

    def __init__(self, boxes, txts, scores, height=1000, width=800):
        self.img = np.zeros((height, width, 3), dtype=np.uint8)
        self.boxes = None if boxes is None else np.array(boxes, dtype=float)
        self.txts = txts
        self.scores = scores


def test_each_page_is_read_and_its_boxes_carry_the_page_number():
    boxes = page_text.read_pages("song.pdf", [1, 2], engine=fake_engine, render=fake_render)
    assert [(b.page, b.text) for b in boxes] == [
        (1, "Refrain"), (1, "si - lence"), (2, "Verses (Solo or Section)")]


def test_a_box_keeps_its_position_and_confidence():
    boxes = page_text.read_pages("song.pdf", [1], engine=fake_engine, render=fake_render)
    assert boxes[1] == TextBox(page=1, top=0.237, bottom=0.247, left=0.36, right=0.44,
                               conf=1.0, text="si - lence")


def test_rapidocr_is_the_default_engine():
    assert page_text.DEFAULT_ENGINE is page_text.rapidocr_engine
    assert page_text.DEFAULT_ENGINE_NAME == "rapidocr"


def test_rapidocr_corner_points_become_fractions_of_the_page():
    result = FakeRapidOCRResult(
        boxes=[[[80, 150], [240, 150], [240, 160], [80, 160]]],
        txts=("Refrain",), scores=(0.99,))
    found = page_text.rapidocr_engine("page-1.png", ocr=lambda path: result)
    assert found == [("Refrain", 0.99, 0.150, 0.160, 0.10, 0.30)]


def test_a_page_with_no_text_gives_no_boxes():
    result = FakeRapidOCRResult(boxes=None, txts=(), scores=())
    assert page_text.rapidocr_engine("page-1.png", ocr=lambda path: result) == []


def test_the_record_is_saved_and_loaded_back_unchanged(tmp_path):
    boxes = page_text.read_pages("song.pdf", [1, 2], engine=fake_engine, render=fake_render)
    page_text.save_page_text(str(tmp_path), boxes, engine_name="fake")
    record = page_text.load_page_text(str(tmp_path))
    assert record["engine"] == "fake"
    assert record["boxes"] == boxes


def test_the_record_is_named_page_text_json(tmp_path):
    page_text.save_page_text(str(tmp_path), [], engine_name="fake")
    assert (tmp_path / "page_text.json").exists()


def test_a_song_with_no_record_loads_as_none(tmp_path):
    assert page_text.load_page_text(str(tmp_path)) is None
