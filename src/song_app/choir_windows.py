"""Choir windows: each of liebharc's systems with its piano pair cut off, for the choir tool.

The choir tool reads the sung notes system by system, in bands of a page
(pdf_systems.SystemBounds). liebharc's homr finds the systems and, in each, the piano
pair (its lowest grand staff); Eero's fork does not tell the piano apart from the choir.
A window is one of liebharc's systems with the piano cut off:

- top: the bottom of the previous system's last staff on the page; for a page's first
  system, the top of the choir tool's first band on that page, else the top of the page;
- bottom: the top line of the upper piano staff; a system with no piano pair reaches the
  top of the next system's first staff, else the bottom of the choir tool's last band on
  the page, else the bottom of the page.

Windows are numbered from 1 across the score and name, by the record's staff numbers
(from 1 down the page), the staves they keep (the choir) and the staves they cut (the
piano pair), so the piano can be put back under its own system at assembly. liebharc's
certainty goes with each window. They are saved in the song folder as choir_windows.json.
A record with no pages, or none at all, gives no windows.
"""
import json
import os
from typing import Dict, List, Optional, Sequence

from .pdf_systems import SystemBounds

RECORD = "choir_windows.json"
WINDOW_FIELDS = ("system", "page", "top", "bottom", "keeps", "cuts", "certain")


def _edge(staves: Dict[int, Dict], number: int, side: str, fallback: float) -> float:
    staff = staves.get(number)
    return staff[side] if staff and side in staff else fallback


def windows(record: Optional[Dict], bands: Optional[Sequence[SystemBounds]] = None) -> List[Dict]:
    """The choir windows for every system in liebharc's record, down the score."""
    if not record:
        return []
    bands_on: Dict[int, List[SystemBounds]] = {}
    for band in bands or []:
        bands_on.setdefault(band.page, []).append(band)
    found: List[Dict] = []
    for page in sorted(record.get("pages", []), key=lambda p: p["page"]):
        staves = {staff["number"]: staff for staff in page.get("staves", [])}
        systems = [system for system in page.get("systems", []) if system.get("staves")]
        page_bands = bands_on.get(page["page"], [])
        band_top = min(b.top for b in page_bands) if page_bands else 0.0
        band_bottom = max(b.bottom for b in page_bands) if page_bands else 1.0
        for n, system in enumerate(systems):
            grand = system.get("grand_staves") or []
            cuts = sorted(grand[-1]) if grand else []
            keeps = [number for number in system["staves"] if number not in cuts]
            top = (_edge(staves, max(systems[n - 1]["staves"]), "bottom", band_top)
                   if n > 0 else band_top)
            if cuts:
                bottom = _edge(staves, cuts[0], "top", band_bottom)
            elif n + 1 < len(systems):
                bottom = _edge(staves, min(systems[n + 1]["staves"]), "top", band_bottom)
            else:
                bottom = band_bottom
            found.append({"system": len(found) + 1, "page": page["page"], "top": top,
                          "bottom": bottom, "keeps": keeps, "cuts": cuts,
                          "certain": system.get("certain")})
    return found


def system_bounds(found: Sequence[Dict]) -> List[SystemBounds]:
    """The windows as the choir tool takes them; their bar ranges are not known yet."""
    return [SystemBounds(index=w["system"], page=w["page"], top=w["top"], bottom=w["bottom"])
            for w in found]


def save_windows(song_dir: str, found: Sequence[Dict]) -> str:
    """Write the windows into the song folder; returns the path."""
    path = os.path.join(song_dir, RECORD)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(list(found), f, ensure_ascii=False, indent=2)
    return path


def load_windows(song_dir: str) -> Optional[List[Dict]]:
    """The song folder's windows, or None when there are none."""
    path = os.path.join(song_dir, RECORD)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)
