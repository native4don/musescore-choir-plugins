"""Dumping a homr fork's token sets, so the vocabulary can be checked without homr.

The script runs inside a fork's venv; these tests cover the parts that need no homr:
reading the token sets off a Vocabulary, working out the commit, and a missing venv.
"""
import json

import pytest

from src.song_app import dump_homr_tokens
from src.song_app.geometry_process import EngineUnavailable


class FakeVocabulary:
    rhythm = {"mp": 3, "barline": 1, "repeatEnd": 2}
    lift = ["_", "#"]
    articulation = {"fermata": 0}
    pitch = ["C4"]
    slur = {"slurStart": 0, "slurStop": 1}
    position = ["upper", "lower"]


class OlderVocabulary:
    rhythm = ["barline"]


def test_each_branch_is_dumped_as_a_sorted_list():
    tokens = dump_homr_tokens.tokens_of(FakeVocabulary())
    assert tokens == {
        "rhythm": ["barline", "mp", "repeatEnd"],
        "lift": ["#", "_"],
        "articulation": ["fermata"],
        "pitch": ["C4"],
        "slur": ["slurStart", "slurStop"],
        "position": ["lower", "upper"],
    }


def test_a_branch_the_fork_lacks_is_left_out():
    assert dump_homr_tokens.tokens_of(OlderVocabulary()) == {"rhythm": ["barline"]}


def test_an_install_from_git_gives_its_recorded_commit():
    direct_url = json.dumps({"url": "https://github.com/eerovil/homr",
                             "vcs_info": {"vcs": "git", "commit_id": "4730a91abcdef"}})
    assert dump_homr_tokens.commit_of(direct_url, "0.7.1", lambda path: None) == "4730a91abcdef"


def test_an_editable_install_gives_the_head_of_its_folder():
    direct_url = json.dumps({"url": "file:///Users/x/homr-upstream", "dir_info": {"editable": True}})
    heads = {"/Users/x/homr-upstream": "d303535fedcba"}
    assert dump_homr_tokens.commit_of(direct_url, "0.7.1", heads.get) == "d303535fedcba"


def test_without_git_the_hash_in_the_version_is_used():
    direct_url = json.dumps({"url": "file:///Users/x/homr-upstream", "dir_info": {"editable": True}})
    assert dump_homr_tokens.commit_of(direct_url, "0.7.1.post97+d303535", lambda path: None) == "d303535"


def test_no_way_to_tell_gives_no_commit():
    assert dump_homr_tokens.commit_of(None, "0.7.1", lambda path: None) is None


def test_a_missing_venv_is_unavailable(tmp_path):
    with pytest.raises(EngineUnavailable):
        dump_homr_tokens.dump("liebharc", str(tmp_path / "out.json"),
                              python=str(tmp_path / "no-venv" / "bin" / "python"))
