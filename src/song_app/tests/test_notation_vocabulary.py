"""The notation vocabulary: one entry per MuseScore item, and what is exported from liebharc's scan.

Each entry names the item the way MuseScore 4 does (palette and name), its kind, its
MusicXML, the homr tokens each fork reads it as, and the text the OCR side matches it by.
The homr tokens are checked against each fork's own token sets, dumped once into
test_files by dump_homr_tokens.py run with that fork's venv python; the test marked omr
dumps them again from the live venvs.
"""
import json
import os
import re
from dataclasses import fields

import pytest

from src.song_app import notation_vocabulary, page_geometry
from src.song_app.pdf_systems import SystemBounds

HERE = os.path.dirname(__file__)
SONG = "my-soul-waits-for-god"
FORKS = {"liebharc": "d303535", "eerovil": "4730a91"}
FIELDS = {"palette", "name", "kind", "musicxml", "homr", "text", "patterns", "notes",
          "lyrics_drop"}

#: The terms provisional_lyrics.py takes out of lyric lines, as notation_vocabulary.yaml held them.
TODAY = {
    "ppp": "dynamics", "pp": "dynamics", "p": "dynamics", "mp": "dynamics",
    "mf": "dynamics", "f": "dynamics", "ff": "dynamics", "fff": "dynamics",
    "sf": "dynamics", "sfz": "dynamics", "fp": "dynamics", "cresc.": "dynamics",
    "dim.": "dynamics", "decresc.": "dynamics",
    "rit.": "tempo", "rall.": "tempo", "accel.": "tempo",
    "D.S.": "jumps", "D.C.": "jumps",
    "opt.": "who sings",
}


def entries():
    return notation_vocabulary.load_entries()


def exports():
    return notation_vocabulary.load_exports()


def dump_of(fork):
    path = os.path.join(HERE, "test_files", f"homr_tokens_{fork}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def all_tokens(dump):
    return set().union(*(set(tokens) for tokens in dump["tokens"].values()))


def liebharc_record():
    path = os.path.join(HERE, "test_files", f"prescan_liebharc_{SONG}.json")
    with open(path, encoding="utf-8") as f:
        return page_geometry.build_record("liebharc", json.load(f))


# The entries

def test_every_entry_has_every_field():
    for entry in entries():
        assert FIELDS <= set(entry), entry.get("name")
        assert set(entry["homr"]) == set(FORKS), entry["name"]


def test_no_two_entries_share_a_palette_and_name():
    keys = [(entry["palette"], entry["name"]) for entry in entries()]
    assert len(keys) == len(set(keys))


def test_every_kind_is_a_known_kind():
    unknown = [entry["name"] for entry in entries() if entry["kind"] not in notation_vocabulary.KINDS]
    assert unknown == []


# homr tokens, against each fork's own

@pytest.mark.parametrize("fork", sorted(FORKS))
def test_the_vocabulary_lists_tokens_for_each_fork(fork):
    assert any(entry["homr"][fork] for entry in entries())


@pytest.mark.parametrize("fork", sorted(FORKS))
def test_every_listed_token_is_in_the_forks_tokens(fork):
    known = all_tokens(dump_of(fork))
    missing = [token for entry in entries() for token in entry["homr"][fork] if token not in known]
    assert missing == []


@pytest.mark.parametrize("fork", sorted(FORKS))
def test_each_token_dump_names_its_forks_commit(fork):
    assert (dump_of(fork)["commit"] or "").startswith(FORKS[fork])


# Text

def test_the_terms_taken_out_of_lyrics_are_todays_twenty_with_their_groups():
    assert notation_vocabulary.text_terms() == TODAY


def test_an_empty_vocabulary_file_has_no_terms(tmp_path):
    path = tmp_path / "vocabulary.yaml"
    path.write_text("", encoding="utf-8")
    assert notation_vocabulary.text_terms(str(path)) == {}


def test_every_pattern_compiles_and_matches_its_examples():
    for entry in entries():
        for pattern in entry["patterns"]:
            assert pattern["examples"], (entry["name"], pattern["regex"])
            for example in pattern["examples"]:
                assert re.fullmatch(pattern["regex"], example), (entry["name"], example)


# What is exported from liebharc's scan

def test_every_liebharc_export_is_in_the_liebharc_record():
    wanted = exports()["liebharc"]
    for page in liebharc_record()["pages"]:
        assert set(wanted["page"]) <= set(page)
        for staff in page["staves"]:
            assert set(wanted["staff"]) <= set(staff)
        for pair in page["pairs"]:
            assert set(wanted["pair"]) <= set(pair)
        for system in page["systems"]:
            assert set(wanted["system"]) <= set(system)


def test_every_mark_exported_from_liebharc_is_a_vocabulary_kind():
    kinds = {entry["kind"] for entry in entries()}
    assert set(exports()["liebharc"]["marks"]) <= kinds


def test_the_shape_sent_to_the_choir_tool_is_system_bounds():
    wanted = exports()["choir_tool"]
    assert wanted["shape"] == "SystemBounds"
    assert wanted["fields"] == [field.name for field in fields(SystemBounds)]


def test_the_choir_windows_record_is_named_with_its_fields():
    from src.song_app import choir_windows
    wanted = exports()["choir_tool"]
    assert wanted["record"] == "choir_windows.json"
    assert wanted["window"] == list(choir_windows.WINDOW_FIELDS)


# The live forks

@pytest.mark.omr
@pytest.mark.parametrize("fork", sorted(FORKS))
def test_each_live_fork_still_has_every_listed_token(fork, tmp_path):
    from src.song_app import dump_homr_tokens
    known = all_tokens(dump_homr_tokens.dump(fork, str(tmp_path / f"homr_tokens_{fork}.json")))
    missing = [token for entry in entries() for token in entry["homr"][fork] if token not in known]
    assert missing == []
