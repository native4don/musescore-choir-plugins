"""The note beside Save settings survives the Publish panel being drawn again.

A saved score makes the server send the page a "state" message, and the whole
panel is rebuilt with a new, empty note. "Saved" then vanished before anyone
read it; in a full run the health re-check of the cleaned score landed right
after a save, which is how test_the_scores_rit_is_listed_and_its_setting_saved
failed in the full suite and never alone. The note is kept per song, as the
chosen choir is, until something changes or clears it.
"""
import os
import re
import time

import pytest
from lxml import etree

from src.song_app import publish, server, state
from src.song_app.tests.test_publish import _bundle
from src.song_app.tests.test_publish_ui import live  # noqa: F401  (the same live app and fake Cloudflare)

from playwright.sync_api import expect  # noqa: E402

pytestmark = pytest.mark.browser

NOTE = "[data-save-note]"


def _wait_for_page_connection(slug, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server.hub.conns.get(slug) and server.hub.loop is not None:
            return
        time.sleep(0.05)
    raise AssertionError("the page never opened its live connection to the app")


def _redraw(page, slug):
    """Send "state" as a saved score does, and wait for the rebuilt panel."""
    page.locator(NOTE).evaluate("el => { el.dataset.beforeRedraw = '1'; }")
    _wait_for_page_connection(slug)
    server.hub.emit(slug, {"type": "state"})
    page.wait_for_function(
        "() => document.querySelector('[data-save-note]')"
        " && !document.querySelector('[data-save-note][data-before-redraw]')",
        timeout=10000)


def _open(page, base, slug):
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(f"{base}/#/song/{slug}")
    expect(page.locator("button.publish-save")).to_be_visible()


def _save(page):
    page.locator("button.publish-save").click()
    expect(page.locator(NOTE)).to_have_text("Saved")


def test_saved_survives_the_panel_being_drawn_again(live, page):
    base, slug, _cf = live
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _open(page, base, slug)
    _save(page)

    _redraw(page, slug)
    expect(page.locator(NOTE)).to_have_text("Saved")
    assert errors == []


def test_a_refused_save_still_says_why_after_a_redraw(live, page):
    base, slug, _cf = live
    _open(page, base, slug)
    page.route("**/publish-settings", lambda route: route.fulfill(
        status=500, content_type="application/json", body='{"detail": "refused for this test"}'))
    page.locator("button.publish-save").click()
    note = page.locator(NOTE)
    expect(note).to_have_class(re.compile(r"\berr\b"))
    said = note.text_content()
    assert said and said != "Saved"

    _redraw(page, slug)
    expect(page.locator(NOTE)).to_have_class(re.compile(r"\berr\b"))
    expect(page.locator(NOTE)).to_have_text(said)


def test_a_refused_publish_still_says_why_after_a_redraw(live, page, monkeypatch, tmp_path):
    # The site refuses part names its voice tree does not know; the reason went into
    # the status line, and a redraw put "Not published yet." back over it.
    from src.song_app.tests.test_voice_tree import _with_tree
    base, slug, cf = live
    _with_tree(cf)
    monkeypatch.setattr(publish, "build_bundle",
                        lambda cleaned, out, part_names=None, **_kw: _bundle(
                            tmp_path, parts=tuple(part_names or ("S1", "A1"))))
    _open(page, base, slug)
    expect(page.locator("[data-voice-places] select")).to_have_count(2)
    page.locator(".publish-section select.publish-choir").select_option("jm")
    page.locator(".publish-section button.publish-btn").click()
    status = page.locator(".publish-section .publish-status")
    reason = "Say where each new part name goes on the site: S1, A1"
    expect(status).to_contain_text(reason)

    _redraw(page, slug)
    expect(page.locator(".publish-section .publish-status")).to_contain_text(reason)


def test_typing_survives_a_redraw_and_is_what_save_sends(live, page):
    # A redraw used to rebuild the inputs from the last save, so a setting typed just
    # before it was lost and Save then sent the old one under "Saved".
    base, slug, _cf = live
    song = state.load(slug)
    root = etree.parse(song.cleaned_path()).getroot()
    voice = root.find("./Score/Staff/Measure/voice")
    first = next(i for i, e in enumerate(voice) if e.tag == "Chord")
    voice.insert(first, etree.fromstring("<StaffText><text>poco rit.</text></StaffText>"))
    marked = song.path("hanget-rit.mscx")
    with open(marked, "wb") as fh:
        fh.write(etree.tostring(root))
    with state.song_lock(slug):
        song = state.load(slug)
        song.data["cleaned"] = os.path.basename(marked)
        song.data["review"] = {"approved_against": state.file_fingerprint(marked)}
        song.save()

    _open(page, base, slug)
    _save(page)
    page.locator("[data-gradual-bpm='1']").fill("50")
    expect(page.locator(NOTE)).to_have_text("Unsaved changes")

    _redraw(page, slug)
    expect(page.locator(NOTE)).to_have_text("Unsaved changes")
    expect(page.locator("[data-gradual-bpm='1']")).to_have_value("50")
    page.locator("button.publish-save").click()
    expect(page.locator(NOTE)).to_have_text("Saved")
    assert state.load(slug).data["publish"]["gradual"] == [{"measure": 1, "bpm": 50, "off": False}]


def test_a_typed_part_name_survives_a_redraw(live, page):
    base, slug, _cf = live
    _open(page, base, slug)
    page.locator("[data-part-name='0']").fill("Tenori 1")
    expect(page.locator(NOTE)).to_have_text("Unsaved changes")

    _redraw(page, slug)
    expect(page.locator("[data-part-name='0']")).to_have_value("Tenori 1")
    expect(page.locator(NOTE)).to_have_text("Unsaved changes")


def test_publishing_still_clears_the_note(live, page):
    base, slug, _cf = live
    _open(page, base, slug)
    _save(page)
    choir = page.locator(".publish-section select.publish-choir")
    expect(choir.locator("option")).to_have_count(4)
    choir.select_option("jm")
    page.locator(".publish-section button.publish-btn").click()
    expect(page.locator(".publish-section .publish-status")).to_contain_text(
        "Published to Joensuun Mieslaulajat (jm)", timeout=15000)

    _redraw(page, slug)
    expect(page.locator(NOTE)).to_have_text("")


def test_opening_the_song_again_starts_with_no_note(live, page):
    base, slug, _cf = live
    _open(page, base, slug)
    _save(page)

    page.evaluate("location.hash = '#/'")        # back to the library
    expect(page.locator(".publish-section")).to_have_count(0)
    page.evaluate(f"location.hash = '#/song/{slug}'")
    expect(page.locator("button.publish-save")).to_be_visible()
    expect(page.locator(NOTE)).to_have_text("")
