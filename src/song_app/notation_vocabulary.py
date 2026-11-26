"""The notation vocabulary: MuseScore 4's items, and how each homr fork and the OCR side read them.

notation_vocabulary.yaml holds `entries`, one per MuseScore item:

- palette and name: MuseScore 4's own;
- kind: one of KINDS;
- musicxml: the MusicXML elements it is written as;
- homr: the tokens each fork reads it as (liebharc, eerovil), checked against each fork;
- text: literal terms the OCR side matches it by;
- patterns: regexes the OCR side matches it by, each with examples;
- notes: what the choir tool should know about it;
- lyrics_drop: whether provisional_lyrics.py takes its text terms out of lyric lines.

It also holds `exports`: what is kept from liebharc's scan, and the shapes sent to the
choir tool (choir_windows.py).
"""
import os
from typing import Dict, List

import yaml

VOCABULARY_PATH = os.path.join(os.path.dirname(__file__), "notation_vocabulary.yaml")

KINDS = (
    "dynamics", "lines", "slurs", "ties", "repeats", "voltas", "jumps", "markers",
    "breaths and pauses", "tempo", "text", "rehearsal marks", "brackets", "layout",
    "lyrics", "who sings",
)


def _load(path: str) -> Dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_entries(path: str = VOCABULARY_PATH) -> List[Dict]:
    """Every entry in the file, in its order."""
    return list(_load(path).get("entries") or [])


def load_exports(path: str = VOCABULARY_PATH) -> Dict:
    """What is exported from liebharc's scan, and the shapes sent to the choir tool."""
    return dict(_load(path).get("exports") or {})


def text_terms(path: str = VOCABULARY_PATH) -> Dict[str, str]:
    """{term: kind} for the text terms taken out of lyric lines. An empty file gives {}."""
    return {str(term): str(entry["kind"])
            for entry in load_entries(path) if entry.get("lyrics_drop")
            for term in (entry.get("text") or [])}
