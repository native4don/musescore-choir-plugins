"""The page geometry records: what each homr engine sees on a song's pages, kept apart.

One record per engine in the song folder (page_geometry_eerovil.json for Eero's fork,
page_geometry_liebharc.json for liebharc's main), so each engine's answer stays its
own and the two can be compared. Positions are fractions of the page, top-left based,
the same measure page_text.json and the system bands use.

Both records share a layout: per page, the staves numbered from the top with the gap
to the next, the pairs of neighboring staves, and the systems with their grand staves
(two staves joined by a brace and read as one instrument, usually piano). Each engine
adds what only it gives: the fork, which joining tests fired, the clef and key areas,
the voltas and its system bands; liebharc, each pair's label and probabilities and
whether each system is certain.
"""
import json
import os
from typing import Dict, List, Optional

REPOSITORIES = {"eerovil": "eerovil/homr", "liebharc": "liebharc/homr"}

# The fork's joining tests, as the probe names them, and how the record names them.
JOIN_TESTS = [
    ("beside_bracket", "bracket"),
    ("at_bar_lines", "bar lines"),
    ("at_clefs", "clefs"),
    ("at_lines", "staff lines"),
]


def record_name(engine: str) -> str:
    return f"page_geometry_{engine}.json"


def _number_staves(raw_staves: List[Dict]):
    """Staves numbered from 1, top to bottom, each with the gap to the next one."""
    ordered = sorted(raw_staves, key=lambda staff: staff["top"])
    number_of = {staff["index"]: n for n, staff in enumerate(ordered, start=1)}
    staves = []
    for n, staff in enumerate(ordered, start=1):
        entry = {"number": n}
        entry.update({key: value for key, value in staff.items() if key != "index"})
        entry["gap_below"] = ordered[n]["top"] - staff["bottom"] if n < len(ordered) else None
        staves.append(entry)
    return staves, number_of


def _numbers(indexes, number_of) -> List[int]:
    return sorted(number_of[i] for i in indexes)


def _fork_page(raw: Dict, staves: List[Dict], number_of: Dict) -> Dict:
    pairs = [
        {
            "upper": number_of[join["upper"]],
            "lower": number_of[join["lower"]],
            "joined_by": [name for key, name in JOIN_TESTS if join.get(key)],
        }
        for join in raw.get("joins", [])
    ]
    systems = [
        {
            "staves": _numbers(group["staves"], number_of),
            "grand_staves": [_numbers(pair, number_of) for pair in group.get("grand_staves", [])],
            "certain": None,
        }
        for group in raw.get("groups", [])
    ]
    return {"pairs": pairs, "systems": systems, "bands": raw.get("bands", [])}


def _liebharc_page(raw: Dict, staves: List[Dict], number_of: Dict) -> Dict:
    pairs = [
        {
            "upper": number_of[pair["upper"]],
            "lower": number_of[pair["lower"]],
            "label": pair["label"],
            "probabilities": dict(pair["probabilities"]),
        }
        for pair in raw.get("pairs", [])
    ]
    systems = [
        {
            "staves": _numbers(system["staves"], number_of),
            "grand_staves": [_numbers(pair, number_of) for pair in system.get("grand_staves", [])],
            "certain": system.get("certain"),
        }
        for system in raw.get("systems", [])
    ]
    return {"pairs": pairs, "systems": systems}


def build_page(raw: Dict) -> Dict:
    """One page of an engine's output in the record's layout."""
    staves, number_of = _number_staves(raw.get("staves", []))
    page = {"page": raw["page"], "width": raw.get("width"), "height": raw.get("height"),
            "staves": staves}
    if "joins" in raw or "groups" in raw:
        page.update(_fork_page(raw, staves, number_of))
    else:
        page.update(_liebharc_page(raw, staves, number_of))
    page["pairs"].sort(key=lambda pair: (pair["upper"], pair["lower"]))
    page["systems"].sort(key=lambda system: system["staves"][0] if system["staves"] else 0)
    return page


def _failure(raw: Dict) -> Dict:
    failure = {"page": raw["page"], "error": raw.get("error", "")}
    if raw.get("traceback"):
        failure["traceback"] = raw["traceback"]
    return failure


def build_record(engine: str, raw: Dict) -> Dict:
    """An engine's whole output as its record: who made it, its pages, the pages it failed on."""
    return {
        "engine": raw.get("engine", "homr"),
        "repository": raw.get("repository", REPOSITORIES.get(engine, engine)),
        "commit": raw.get("commit"),
        "dpi": raw.get("dpi"),
        "available": True,
        "pages": [build_page(page) for page in raw.get("pages", [])],
        "failed_pages": [_failure(failure) for failure in raw.get("failed_pages", [])],
    }


def unavailable_record(engine: str, error: str) -> Dict:
    """The record of an engine that could not run at all; it holds no pages."""
    return {
        "engine": "homr",
        "repository": REPOSITORIES.get(engine, engine),
        "commit": None,
        "dpi": None,
        "available": False,
        "error": error,
        "pages": [],
        "failed_pages": [],
    }


def save_page_geometry(song_dir: str, engine: str, record: Dict) -> str:
    """Write an engine's record into the song folder; returns its path."""
    path = os.path.join(song_dir, record_name(engine))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return path


def load_page_geometry(song_dir: str, engine: str) -> Optional[Dict]:
    """An engine's record, or None when there is none."""
    path = os.path.join(song_dir, record_name(engine))
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)
