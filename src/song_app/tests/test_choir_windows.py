"""Choir windows: each of liebharc's systems with its piano pair cut off, for the choir tool.

Uses liebharc's real output on "My Soul Waits for God" (test_files). Pages 1 and 2:
every system has a piano pair at the bottom. Page 3: two systems with no grand staff,
neither certain. Staves are the record's, numbered from 1 down the page.
"""
import json
import os

from src.song_app import choir_windows, page_geometry
from src.song_app.pdf_systems import SystemBounds

HERE = os.path.dirname(__file__)
SONG = "my-soul-waits-for-god"

#: (page, staves kept, staves cut) for each system, down the score.
EXPECTED = [
    (1, [1, 2], [3, 4]),
    (1, [5, 6], [7, 8]),
    (2, [1, 2], [3, 4]),
    (2, [5], [6, 7]),
    (2, [8], [9, 10]),
    (3, [1], []),
    (3, [2, 3], []),
]

#: The choir tool's bands, one per page, as Eero's system finder gives them on this song.
BANDS = [
    SystemBounds(index=1, page=1, top=0.150, bottom=0.900),
    SystemBounds(index=2, page=2, top=0.040, bottom=0.950),
    SystemBounds(index=3, page=3, top=0.300, bottom=0.700),
]


def record():
    path = os.path.join(HERE, "test_files", f"prescan_liebharc_{SONG}.json")
    with open(path, encoding="utf-8") as f:
        return page_geometry.build_record("liebharc", json.load(f))


def staff(rec, page, number):
    page_ = next(p for p in rec["pages"] if p["page"] == page)
    return next(s for s in page_["staves"] if s["number"] == number)


def windows(bands=BANDS):
    return choir_windows.windows(record(), bands)


# Which staves

def test_there_is_one_window_per_system_numbered_from_1_across_the_score():
    found = windows()
    assert [w["system"] for w in found] == list(range(1, len(EXPECTED) + 1))
    assert [w["page"] for w in found] == [page for page, _, _ in EXPECTED]


def test_each_window_keeps_the_choir_staves_and_cuts_the_piano_pair():
    assert [(w["page"], w["keeps"], w["cuts"]) for w in windows()] == EXPECTED


def test_staff_numbers_start_at_1():
    numbers = [n for w in windows() for n in w["keeps"] + w["cuts"]]
    assert min(numbers) == 1 and 0 not in numbers


def test_every_window_has_the_fields_named_for_the_choir_tool():
    for w in windows():
        assert list(w) == list(choir_windows.WINDOW_FIELDS)


def test_liebharcs_certainty_is_carried_with_each_window():
    assert [w["certain"] for w in windows()] == [True] * 5 + [False] * 2


# Where each window starts and ends

def test_a_window_ends_at_the_top_of_its_upper_piano_staff():
    rec = record()
    for w in windows():
        if w["cuts"]:
            assert w["bottom"] == staff(rec, w["page"], w["cuts"][0])["top"]


def test_a_window_starts_at_the_bottom_of_the_previous_systems_last_staff():
    rec = record()
    found = windows()
    for before, w in zip(found, found[1:]):
        if before["page"] == w["page"]:
            last = max(before["keeps"] + before["cuts"])
            assert w["top"] == staff(rec, w["page"], last)["bottom"]


def test_a_pages_first_window_starts_at_the_top_of_the_choir_tools_band():
    found = windows()
    firsts = [w for n, w in enumerate(found) if n == 0 or found[n - 1]["page"] != w["page"]]
    assert [w["top"] for w in firsts] == [band.top for band in BANDS]


def test_without_a_band_on_its_page_a_first_window_starts_at_the_top_of_the_page():
    found = windows(bands=[])
    assert [w["top"] for w in found if w["system"] in (1, 3, 6)] == [0.0, 0.0, 0.0]


def test_a_system_with_no_piano_pair_reaches_the_next_system_or_the_band_bottom():
    rec = record()
    found = windows()
    assert found[5]["bottom"] == staff(rec, 3, 2)["top"]
    assert found[6]["bottom"] == BANDS[2].bottom


def test_a_last_system_with_no_piano_pair_and_no_band_reaches_the_page_bottom():
    assert windows(bands=[])[6]["bottom"] == 1.0


def test_nothing_to_read_gives_no_windows():
    assert choir_windows.windows(page_geometry.unavailable_record("liebharc", "no venv"), BANDS) == []
    assert choir_windows.windows(None, BANDS) == []


# To the choir tool

def test_the_windows_go_to_the_choir_tool_as_system_bounds():
    found = windows()
    bounds = choir_windows.system_bounds(found)
    assert all(isinstance(b, SystemBounds) for b in bounds)
    assert [(b.index, b.page, b.top, b.bottom) for b in bounds] == [
        (w["system"], w["page"], w["top"], w["bottom"]) for w in found]
    assert all(b.measure_start == 0 and b.measure_end == 0 for b in bounds)


def test_saving_and_loading_the_windows_gives_them_back(tmp_path):
    found = windows()
    path = choir_windows.save_windows(str(tmp_path), found)
    assert os.path.basename(path) == "choir_windows.json"
    assert choir_windows.load_windows(str(tmp_path)) == found


def test_a_song_folder_without_windows_loads_none(tmp_path):
    assert choir_windows.load_windows(str(tmp_path)) is None
