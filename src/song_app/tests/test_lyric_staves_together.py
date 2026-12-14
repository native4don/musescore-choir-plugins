"""Two systems' staff positions found at the same time are both answered and both kept.

The app answers on several threads of one process. Each lookup read
.pages/lyric-staves.json, added its system and wrote it back through a temporary file
named by the process alone, so two at once shared that file: the second rename found
it gone and the route answered "no staves", which the lyric editor then kept, and
one system's positions could be written over the other's.
"""
import json
import os
import threading

from src.song_app import pipeline, state
from src.song_app.tests.test_lyric_boxes_api import needs_poppler, song  # noqa: F401  (the Virta copy)


@needs_poppler
def test_two_systems_found_at_once_both_come_back_and_are_both_saved(song, monkeypatch):
    _api, slug, dest = song
    current = state.load(slug)
    cleaned, pdf = current.cleaned_path(), current.source_path("pdf")

    # Hold both lookups at the save, so they meet there every time, not now and then.
    meet = threading.Barrier(2)
    real_replace = os.replace

    def held(src, dst):
        if str(dst).endswith("lyric-staves.json"):
            try:
                meet.wait(timeout=3)
            except threading.BrokenBarrierError:
                pass
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", held)

    answers, errors = {}, []

    def find(index):
        try:
            answers[index] = pipeline.lyric_staves(str(dest), pdf, cleaned, index)
        except Exception as exc:  # what the route would turn into "no staves"
            errors.append(f"system {index + 1}: {exc!r}")

    threads = [threading.Thread(target=find, args=(i,)) for i in (0, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)

    assert errors == []
    assert all(answers[i]["rows"] for i in (0, 2))
    saved = json.loads((dest / ".pages" / "lyric-staves.json").read_text())
    assert {str(answers[i]["crop"]) for i in (0, 2)} <= set(saved)
