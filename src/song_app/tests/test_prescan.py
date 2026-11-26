"""The prescan: page geometry from two homr engines and page text from RapidOCR, read once.

The engines are replaced by fakes that return what each engine really returned on
"My Soul Waits for God" (saved by the probes in test_files), so these run without homr.
On that song every system has a piano; in the four-staff systems the top two staves
are the choir and the bottom two the piano.
"""
import json
import os

from src.song_app import page_geometry, page_text, prescan

HERE = os.path.dirname(__file__)
SONG = "my-soul-waits-for-god"


def raw(engine):
    path = os.path.join(HERE, "test_files", f"prescan_{engine}_{SONG}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def record_of(engine):
    return page_geometry.build_record(engine, raw(engine))


def page_of(record, number):
    return next(p for p in record["pages"] if p["page"] == number)


def pair_of(page, upper, lower):
    return next(p for p in page["pairs"] if (p["upper"], p["lower"]) == (upper, lower))


# The record

def test_saving_and_loading_a_record_gives_back_the_same_pages(tmp_path):
    record = record_of("liebharc")
    path = page_geometry.save_page_geometry(str(tmp_path), "liebharc", record)
    assert os.path.basename(path) == "page_geometry_liebharc.json"
    assert page_geometry.load_page_geometry(str(tmp_path), "liebharc") == record


def test_loading_a_record_that_is_not_there_gives_none(tmp_path):
    assert page_geometry.load_page_geometry(str(tmp_path), "eerovil") is None


def test_a_record_names_its_engine_repository_commit_and_dpi():
    source = raw("eerovil")
    source["commit"] = "4730a91"
    record = page_geometry.build_record("eerovil", source)
    assert (record["engine"], record["repository"], record["commit"], record["dpi"]) == (
        "homr", "eerovil/homr", "4730a91", 200)
    assert record["available"] is True


def test_staves_are_numbered_from_the_top_with_the_gap_to_the_next():
    page = page_of(record_of("liebharc"), 1)
    staves = page["staves"]
    assert [s["number"] for s in staves] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert [s["top"] for s in staves] == sorted(s["top"] for s in staves)
    assert abs(staves[0]["gap_below"] - (staves[1]["top"] - staves[0]["bottom"])) < 1e-9
    assert staves[-1]["gap_below"] is None


def test_the_fork_keeps_which_joining_tests_fired_for_each_pair():
    page = page_of(record_of("eerovil"), 1)
    assert pair_of(page, 1, 2)["joined_by"] == ["bracket", "staff lines"]
    assert pair_of(page, 4, 5)["joined_by"] == []


def test_liebharc_keeps_each_pairs_label_and_all_three_probabilities():
    pair = pair_of(page_of(record_of("liebharc"), 1), 3, 4)
    assert pair["label"] == "grand staff"
    assert set(pair["probabilities"]) == {"separate", "same system", "grand staff"}
    assert pair["probabilities"]["grand staff"] > 0.99


def test_liebharc_systems_keep_their_staves_and_certainty():
    page = page_of(record_of("liebharc"), 1)
    assert [s["staves"] for s in page["systems"]] == [[1, 2, 3, 4], [5, 6, 7, 8]]
    assert [s["certain"] for s in page["systems"]] == [True, True]


def test_the_fork_keeps_clef_and_key_areas_per_staff():
    record = record_of("eerovil")
    assert [len(s["clef_areas"]) for s in page_of(record, 1)["staves"]] == [1] * 8
    assert len(page_of(record, 2)["staves"][1]["clef_areas"]) == 0


def test_the_fork_keeps_voltas_per_staff():
    staves = page_of(record_of("eerovil"), 1)["staves"]
    assert [len(s["voltas"]) for s in staves] == [0, 0, 0, 0, 1, 0, 1, 0]


def test_the_fork_keeps_its_system_bands_as_given():
    record = record_of("eerovil")
    assert len(page_of(record, 1)["bands"]) == 2
    assert len(page_of(record, 2)["bands"]) == 1
    assert "bands" not in page_of(record_of("liebharc"), 1)


# Against the page

def test_both_engines_find_the_songs_five_systems():
    for engine in ("eerovil", "liebharc"):
        record = record_of(engine)
        assert [len(page_of(record, n)["systems"]) for n in (1, 2)] == [2, 3], engine


def test_liebharc_finds_one_piano_pair_at_the_bottom_of_each_system():
    record = record_of("liebharc")
    for number in (1, 2):
        for system in page_of(record, number)["systems"]:
            assert system["grand_staves"] == [system["staves"][-2:]]


def test_the_fork_record_keeps_its_own_grand_staves():
    system = page_of(record_of("eerovil"), 1)["systems"][0]
    assert system["grand_staves"] == [[1, 2], [3, 4]]
    assert system["certain"] is None


# The runner

def make_song(tmp_path):
    song = tmp_path / SONG
    song.mkdir()
    (song / ".song.json").write_text(json.dumps({"sources": {"pdf": "Song .pdf"}}))
    (song / "Song .pdf").write_bytes(b"%PDF")
    (song / "scanned_cleaned.breaks.render.pdf").write_bytes(b"%PDF")
    return str(song)


def fake_engine(name, failed=(), calls=None):
    def engine(pdf_path, pages):
        if calls is not None:
            calls.append((name, pdf_path, list(pages)))
        source = raw(name)
        source["pages"] = [p for p in source["pages"]
                           if p["page"] in pages and p["page"] not in failed]
        source["failed_pages"] = [{"page": n, "error": "No noteheads found"} for n in failed]
        return source
    return engine


def broken_engine(pdf_path, pages):
    raise RuntimeError("homr-upstream-venv not found")


def fake_render(pdf_path, page, workdir):
    return f"{workdir}/page-{page}.png"


def fake_text(image_path, failing_page=None):
    if failing_page and image_path.endswith(f"page-{failing_page}.png"):
        raise RuntimeError("OCR failed")
    return [("Refrain", 1.0, 0.15, 0.16, 0.20, 0.30)]


def run(song, pages=None, engines=None, text=fake_text):
    return prescan.run_prescan(
        song,
        pages=pages,
        geometry_engines=engines or {"eerovil": fake_engine("eerovil"),
                                     "liebharc": fake_engine("liebharc")},
        text_engine=text,
        render=fake_render,
        page_count=lambda pdf_path: 3,
    )


def test_the_prescan_writes_both_geometry_records_and_the_page_text(tmp_path):
    song = make_song(tmp_path)
    run(song)
    for engine in ("eerovil", "liebharc"):
        record = page_geometry.load_page_geometry(song, engine)
        assert [p["page"] for p in record["pages"]] == [1, 2, 3]
    assert [b.page for b in page_text.load_page_text(song)["boxes"]] == [1, 2, 3]


def test_the_pdf_comes_from_the_song_json(tmp_path):
    song = make_song(tmp_path)
    calls = []
    run(song, engines={"eerovil": fake_engine("eerovil", calls=calls)})
    assert calls == [("eerovil", os.path.join(song, "Song .pdf"), [1, 2, 3])]


def test_only_the_pages_asked_for_are_read(tmp_path):
    song = make_song(tmp_path)
    run(song, pages=[2])
    assert [p["page"] for p in page_geometry.load_page_geometry(song, "liebharc")["pages"]] == [2]
    assert [b.page for b in page_text.load_page_text(song)["boxes"]] == [2]


def test_a_page_one_engine_fails_on_is_recorded_and_the_rest_go_on(tmp_path):
    song = make_song(tmp_path)
    run(song, engines={"eerovil": fake_engine("eerovil", failed=[2]),
                       "liebharc": fake_engine("liebharc")})
    fork = page_geometry.load_page_geometry(song, "eerovil")
    assert [p["page"] for p in fork["pages"]] == [1, 3]
    assert fork["failed_pages"] == [{"page": 2, "error": "No noteheads found"}]
    assert 2 in [p["page"] for p in page_geometry.load_page_geometry(song, "liebharc")["pages"]]
    assert 2 in [b.page for b in page_text.load_page_text(song)["boxes"]]


def test_an_engine_that_cannot_run_is_recorded_as_unavailable(tmp_path):
    song = make_song(tmp_path)
    run(song, engines={"eerovil": fake_engine("eerovil"), "liebharc": broken_engine})
    upstream = page_geometry.load_page_geometry(song, "liebharc")
    assert upstream["available"] is False
    assert "homr-upstream-venv not found" in upstream["error"]
    assert upstream["pages"] == []
    assert len(page_geometry.load_page_geometry(song, "eerovil")["pages"]) == 3


def test_a_page_the_ocr_fails_on_is_recorded_and_its_geometry_kept(tmp_path):
    song = make_song(tmp_path)
    run(song, text=lambda image_path: fake_text(image_path, failing_page=3))
    with open(os.path.join(song, "page_text.json"), encoding="utf-8") as f:
        saved = json.load(f)
    assert [f["page"] for f in saved["failed_pages"]] == [3]
    assert [b.page for b in page_text.load_page_text(song)["boxes"]] == [1, 2]
    assert 3 in [p["page"] for p in page_geometry.load_page_geometry(song, "liebharc")["pages"]]


def test_the_summary_counts_each_page_and_claims_nothing_for_failures(tmp_path):
    song = make_song(tmp_path)
    summary = run(song, engines={"eerovil": fake_engine("eerovil", failed=[3]),
                                 "liebharc": fake_engine("liebharc")})
    assert summary["engines"]["liebharc"]["pages"][1] == {"staves": 8, "systems": 2}
    assert 3 not in summary["engines"]["eerovil"]["pages"]
    assert summary["engines"]["eerovil"]["failed"] == [3]
    assert summary["text"]["pages"] == {1: 1, 2: 1, 3: 1}
    assert summary["text"]["failed"] == []
