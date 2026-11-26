"""The two homr geometry engines: each runs as its own process in its own venv.

The prescan's runner never imports homr. Each engine module is two things: on the
app side, read_geometry(pdf, pages, progress) runs the module as a script with its
venv's python; inside that venv, the script reads the pages (the probe's code) and
writes the engine's output, commit included, to a JSON file.

Most tests here stand a stub on disk in for the venv's python, so they run in the
shared venv. The tests marked omr run the real engines on "My Soul Waits for God"
and skip when an engine's venv is not there. On that song every system has a piano;
in the four-staff systems the top two staves are the choir and the bottom two the
piano. Five systems: two on page 1, three on page 2.
"""
import json
import os
import shutil
import stat
import subprocess
import sys

import pytest

from src.song_app import (geometry_process, homr_geometry_eerovil, homr_geometry_liebharc,
                          page_geometry, prescan)

ENGINES = [homr_geometry_eerovil, homr_geometry_liebharc]
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
SONG_DIR = os.path.join(REPO_ROOT, "songs", "my-soul-waits-for-god")


# Stubs

def stub_python(tmp_path, output, exit_code=0, name="python"):
    """A fake venv python: records its arguments, prints noise and a page count,
    writes `output` as the engine's JSON, and exits with `exit_code`."""
    args_file = tmp_path / f"{name}.args"
    body = "\n".join([
        "#!/usr/bin/env bash",
        'out="$3"',
        f'printf "%s\\n" "$@" > "{args_file}"',
        'echo "Loading models ..."',
        "shift 3",
        "n=$#; i=0",
        'for p in "$@"; do i=$((i+1)); echo "page $i of $n" >&2; done',
        f"cat > \"$out\" <<'EOF'\n{json.dumps(output)}\nEOF",
        'echo "homr: done"',
        f"exit {exit_code}",
        "",
    ])
    path = tmp_path / name
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path), args_file


def worker_output(engine, pages=(1, 2)):
    return {"engine": "homr", "repository": f"{engine}/homr", "commit": "abc1234",
            "dpi": 200, "pages": [{"page": p, "staves": []} for p in pages],
            "failed_pages": []}


def make_song(tmp_path):
    song = tmp_path / "song"
    song.mkdir()
    (song / ".song.json").write_text(json.dumps({"sources": {"pdf": "Song .pdf"}}))
    (song / "Song .pdf").write_bytes(b"%PDF")
    return str(song)


def fake_render(pdf_path, page, workdir):
    return f"{workdir}/page-{page}.png"


def fake_text(image_path):
    return [("Refrain", 1.0, 0.15, 0.16, 0.20, 0.30)]


# The engine modules, app side

@pytest.mark.parametrize("engine", ENGINES, ids=lambda m: m.NAME)
def test_each_engine_module_imports_without_homr(engine):
    assert callable(engine.read_geometry)
    assert "homr" not in sys.modules


@pytest.mark.parametrize("engine", ENGINES, ids=lambda m: m.NAME)
def test_an_engine_whose_venv_is_missing_is_unavailable(engine, tmp_path, monkeypatch):
    missing = str(tmp_path / "no-venv" / "bin" / "python")
    monkeypatch.setenv(engine.PYTHON_ENV, missing)
    with pytest.raises(geometry_process.EngineUnavailable) as raised:
        engine.read_geometry("song.pdf", [1])
    assert missing in str(raised.value)


@pytest.mark.parametrize("engine", ENGINES, ids=lambda m: m.NAME)
def test_an_engine_runs_its_script_with_its_venvs_python(engine, tmp_path, monkeypatch):
    python, args_file = stub_python(tmp_path, worker_output(engine.NAME))
    monkeypatch.setenv(engine.PYTHON_ENV, python)
    found = engine.read_geometry("/songs/Song .pdf", [1, 2])
    args = args_file.read_text().splitlines()
    assert args[0] == os.path.abspath(engine.__file__)
    assert args[1] == "/songs/Song .pdf"
    assert args[3:] == ["1", "2"]
    assert found == worker_output(engine.NAME)


@pytest.mark.parametrize("engine", ENGINES, ids=lambda m: m.NAME)
def test_a_worker_that_dies_raises_with_the_end_of_its_output(engine, tmp_path, monkeypatch):
    python, _ = stub_python(tmp_path, worker_output(engine.NAME), exit_code=3)
    monkeypatch.setenv(engine.PYTHON_ENV, python)
    with pytest.raises(geometry_process.EngineFailed) as raised:
        engine.read_geometry("song.pdf", [1])
    assert "exited 3" in str(raised.value)
    assert "homr: done" in str(raised.value)


@pytest.mark.parametrize("engine", ENGINES, ids=lambda m: m.NAME)
def test_only_the_workers_page_count_reaches_progress(engine, tmp_path, monkeypatch):
    python, _ = stub_python(tmp_path, worker_output(engine.NAME))
    monkeypatch.setenv(engine.PYTHON_ENV, python)
    lines = []
    engine.read_geometry("song.pdf", [1, 2], progress=lines.append)
    assert lines == ["page 1 of 2", "page 2 of 2"]


# The commits

def test_the_forks_commit_comes_from_its_direct_url():
    text = ('{"url":"https://github.com/eerovil/homr.git","vcs_info":{"vcs":"git",'
            '"commit_id":"4730a919cebf9fc10c874eae4e06bb392aedc9a4","requested_revision":"main"}}')
    assert homr_geometry_eerovil.commit_from_direct_url(text) == (
        "4730a919cebf9fc10c874eae4e06bb392aedc9a4")


def test_an_editable_install_has_no_commit_in_its_direct_url():
    text = '{"url":"file:///x/homr-upstream","dir_info":{"editable":true}}'
    assert homr_geometry_eerovil.commit_from_direct_url(text) is None


def test_liebharcs_commit_falls_back_to_the_hash_in_its_version(tmp_path):
    assert homr_geometry_liebharc.commit_from_version("0.7.1.post97+d303535") == "d303535"
    assert homr_geometry_liebharc.commit_from_version("0.7.1") is None
    assert homr_geometry_liebharc.source_commit(str(tmp_path), "0.7.1.post97+d303535") == "d303535"


def test_liebharcs_commit_comes_from_git_first(tmp_path):
    source = str(tmp_path)
    subprocess.run(["git", "init", "-q", source], check=True)
    subprocess.run(["git", "-C", source, "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    head = subprocess.run(["git", "-C", source, "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()
    assert homr_geometry_liebharc.commit_from_git(source) == head
    assert homr_geometry_liebharc.source_commit(source, "0.7.1.post97+d303535") == head
    assert homr_geometry_liebharc.commit_from_git(str(tmp_path / "not-there")) is None


# The prescan with its default engines

def test_the_prescans_default_engines_are_the_two_homr_engines():
    engines = prescan.default_engines()
    assert engines == {"eerovil": homr_geometry_eerovil.read_geometry,
                       "liebharc": homr_geometry_liebharc.read_geometry}


def test_without_their_venvs_both_engines_are_recorded_unavailable_and_text_runs(
        tmp_path, monkeypatch):
    song = make_song(tmp_path)
    for engine in ENGINES:
        monkeypatch.setenv(engine.PYTHON_ENV, str(tmp_path / f"no-{engine.NAME}" / "python"))
    summary = prescan.run_prescan(song, pages=[1], text_engine=fake_text, render=fake_render)
    for engine in ENGINES:
        record = page_geometry.load_page_geometry(song, engine.NAME)
        assert record["available"] is False
        assert f"no-{engine.NAME}" in record["error"]
    assert summary["text"]["pages"] == {1: 1}


def test_a_worker_that_dies_is_recorded_unavailable_by_the_prescan(tmp_path, monkeypatch):
    song = make_song(tmp_path)
    python, _ = stub_python(tmp_path, worker_output("liebharc"), exit_code=3)
    monkeypatch.setenv(homr_geometry_liebharc.PYTHON_ENV, python)
    prescan.run_prescan(song, pages=[1],
                        geometry_engines={"liebharc": homr_geometry_liebharc.read_geometry},
                        text_engine=fake_text, render=fake_render)
    record = page_geometry.load_page_geometry(song, "liebharc")
    assert record["available"] is False
    assert "exited 3" in record["error"]


def test_the_prescan_names_each_engine_in_its_page_count(tmp_path, monkeypatch):
    song = make_song(tmp_path)
    for engine in ENGINES:
        python, _ = stub_python(tmp_path, worker_output(engine.NAME), name=engine.NAME)
        monkeypatch.setenv(engine.PYTHON_ENV, python)
    lines = []
    prescan.run_prescan(song, pages=[1, 2], text_engine=fake_text, render=fake_render,
                        progress=lines.append)
    assert lines == ["eerovil: page 1 of 2", "eerovil: page 2 of 2",
                     "liebharc: page 1 of 2", "liebharc: page 2 of 2",
                     "text: page 1 of 2", "text: page 2 of 2"]


def test_the_command_prints_a_running_page_count_and_writes_the_records(
        tmp_path, monkeypatch, capsys):
    song = make_song(tmp_path)
    for engine in ENGINES:
        python, _ = stub_python(tmp_path, worker_output(engine.NAME), name=engine.NAME)
        monkeypatch.setenv(engine.PYTHON_ENV, python)
    code = prescan.main([song, "--pages", "1", "2"], text_engine=fake_text, render=fake_render)
    printed = capsys.readouterr().out
    assert code == 0
    for line in ("eerovil: page 1 of 2", "eerovil: page 2 of 2", "liebharc: page 1 of 2",
                 "liebharc: page 2 of 2", "text: page 1 of 2", "text: page 2 of 2"):
        assert line in printed
    for engine in ENGINES:
        assert page_geometry.load_page_geometry(song, engine.NAME)["available"] is True


# The real engines, against the page

SYSTEMS = {1: [[1, 2, 3, 4], [5, 6, 7, 8]], 2: [[1, 2, 3, 4], [5, 6, 7], [8, 9, 10]]}
PIANO_PAIRS = {1: [[[3, 4]], [[7, 8]]], 2: [[[3, 4]], [[6, 7]], [[9, 10]]]}


def needs(engine):
    if not os.access(engine.venv_python(), os.X_OK):
        pytest.skip(f"{engine.NAME}: no venv python at {engine.venv_python()}")
    if not os.path.exists(os.path.join(SONG_DIR, ".song.json")):
        pytest.skip(f"no test song at {SONG_DIR}")


@pytest.fixture(scope="module")
def real():
    """Each real engine's record of pages 1 and 2, read once for the module."""
    found = {}

    def read(engine):
        if engine.NAME not in found:
            needs(engine)
            raw = engine.read_geometry(prescan.song_pdf(SONG_DIR), [1, 2])
            found[engine.NAME] = page_geometry.build_record(engine.NAME, raw)
        return found[engine.NAME]
    return read


def page_of(record, number):
    return next(p for p in record["pages"] if p["page"] == number)


@pytest.mark.omr
def test_the_fork_finds_the_five_systems(real):
    record = real(homr_geometry_eerovil)
    assert record["failed_pages"] == []
    for number, systems in SYSTEMS.items():
        assert [s["staves"] for s in page_of(record, number)["systems"]] == systems, number
    assert record["commit"].startswith("4730a91")


@pytest.mark.omr
def test_liebharc_finds_one_certain_piano_pair_at_the_bottom_of_each_system(real):
    record = real(homr_geometry_liebharc)
    assert record["failed_pages"] == []
    for number, systems in SYSTEMS.items():
        page = page_of(record, number)
        assert [s["staves"] for s in page["systems"]] == systems, number
        assert [s["grand_staves"] for s in page["systems"]] == PIANO_PAIRS[number], number
        assert all(s["certain"] is True for s in page["systems"]), number
    assert record["commit"].startswith("d303535")


@pytest.mark.omr
def test_the_prescan_with_its_default_engines_writes_both_records(tmp_path):
    for engine in ENGINES:
        needs(engine)
    song = tmp_path / "my-soul-waits-for-god"
    song.mkdir()
    pdf = prescan.song_pdf(SONG_DIR)
    shutil.copy(os.path.join(SONG_DIR, ".song.json"), song / ".song.json")
    shutil.copy(pdf, song / os.path.basename(pdf))
    prescan.run_prescan(str(song), pages=[1], text_engine=fake_text, render=fake_render)
    for engine in ENGINES:
        record = page_geometry.load_page_geometry(str(song), engine.NAME)
        assert record["available"] is True, record.get("error")
        assert record["commit"]
        assert record["dpi"]
        assert [p["page"] for p in record["pages"]] == [1]
