"""Provisional lyrics: a first draft of each system's words, from the page text record.

The rules, all deterministic:

- A system's text is every box whose middle lies inside its band, on its page.
- Boxes whose middles lie within half a typical box height of each other are one
  line, read left to right.
- A line is lyrics when it has at least three boxes and most of them were read
  with confidence 0.9 or more. Several lyric lines in one system are its verses,
  top to bottom.
- A line is cleaned: notation words in the vocabulary are taken out, a verse
  number at the start ("1.", "1.In", or one with junk before it, "sJus 3.In") is
  taken out, "si - lence" is joined as "si-lence", a word split at the line's end
  keeps its dash ("shak-"), and a dash after punctuation (an extender line,
  "God.-" or "hope,—") is dropped.
- A line's syllables are counted the way the Lyrics page counts slots, and a line
  goes into a part's box only where the count matches that part's slots.

Misreads and pencil marks inside a lyric line are not caught here; they are for
the person to correct against the page.
"""
import os
import re
from statistics import median
from typing import Dict, List

from . import notation_vocabulary
from .page_text import TextBox

VOCABULARY_PATH = notation_vocabulary.VOCABULARY_PATH
CONFIDENT = 0.9
MIN_LYRIC_BOXES = 3


def load_vocabulary(path: str = VOCABULARY_PATH) -> Dict[str, str]:
    """{term: group} for the notation words taken out of lyric lines; an empty file gives {}.

    The group is the entry's kind in the notation vocabulary (notation_vocabulary.text_terms).
    """
    return notation_vocabulary.text_terms(path)


def middle(box: TextBox) -> float:
    return (box.top + box.bottom) / 2


def boxes_in_band(boxes: List[TextBox], band: Dict) -> List[TextBox]:
    """The boxes on the band's page whose middles lie between its top and bottom."""
    return [b for b in boxes
            if b.page == band["page"] and band["top"] <= middle(b) <= band["bottom"]]


def lines_of(boxes: List[TextBox]) -> List[List[TextBox]]:
    """The boxes grouped into lines, top to bottom, each line read left to right."""
    if not boxes:
        return []
    height = median(b.bottom - b.top for b in boxes)
    lines: List[List[TextBox]] = []
    centre = 0.0
    for box in sorted(boxes, key=middle):
        if lines and abs(middle(box) - centre) <= height / 2:
            lines[-1].append(box)
            centre = sum(middle(b) for b in lines[-1]) / len(lines[-1])
        else:
            lines.append([box])
            centre = middle(box)
    return [sorted(line, key=lambda b: b.left) for line in lines]


def is_lyric_line(line: List[TextBox]) -> bool:
    sure = sum(1 for b in line if b.conf >= CONFIDENT)
    return len(line) >= MIN_LYRIC_BOXES and sure * 2 > len(line)


def clean_line(text: str, vocabulary: Dict[str, str]) -> str:
    """One line of OCR text as lyric text, by the rules in the module's description."""
    text = " ".join(token for token in text.split() if token not in vocabulary)
    text = re.sub(r"^(\S+\s+)?\d+\.\s*", "", text)
    text = re.sub(r"([.,;:!?])[-–—]+", r"\1", text)
    text = re.sub(r"\s+-\s+", "-", text)
    text = re.sub(r"\s+-$", "-", text)
    return text


def syllable_count(text: str) -> int:
    """Syllables in lyric text: each hyphen-separated piece with a letter or digit, and each `_`."""
    count = 0
    for word in text.split():
        for piece in word.split("-"):
            if piece == "_" or any(c.isalnum() for c in piece):
                count += 1
    return count


def fits(text: str, capacity: int) -> bool:
    return syllable_count(text) == capacity


def system_lyrics(boxes: List[TextBox], band: Dict, vocabulary: Dict[str, str]) -> List[str]:
    """A system's lyric lines, cleaned, top to bottom (one per verse)."""
    lines = lines_of(boxes_in_band(boxes, band))
    return [clean_line(" ".join(b.text for b in line), vocabulary)
            for line in lines if is_lyric_line(line)]


def import_boxes(lines: List[str], capacities: Dict[str, int],
                 part_ids: Dict[str, int]) -> Dict[int, Dict[str, str]]:
    """{verse: {staff id: text}} for one system: each line into every part whose slots it fits.

    A part with no slots in the system has no box there and gets nothing. A verse no
    part fits is left out, for the person to type.
    """
    out: Dict[int, Dict[str, str]] = {}
    for verse, text in enumerate(lines, start=1):
        placed = {str(part_ids[name]): text for name, slots in capacities.items()
                  if name in part_ids and slots > 0 and fits(text, slots)}
        if placed:
            out[verse] = placed
    return out
