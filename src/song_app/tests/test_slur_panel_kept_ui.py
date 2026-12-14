"""The slur card keeps what the person picked when the Fix panel is drawn again.

A saved score makes the server send the page a "state" message, and the panel is
rebuilt. The card then started over at bar 1 with Record slur disabled, so the
picked bar, notes and reason were gone; in a full run that is how
test_a_reason_is_required_and_the_score_is_left_alone_without_one failed and never
alone. They are kept per song until a slur is recorded or the song is opened again.
"""
import time

import pytest

from src.song_app import server
from src.song_app.tests.test_slur_panel_ui import (  # noqa: F401  (the same live app)
    WHY, _fixes, _open_fix, _pick_bar, live)

from playwright.sync_api import expect  # noqa: E402

pytestmark = pytest.mark.browser


def _wait_for_page_connection(slug, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server.hub.conns.get(slug) and server.hub.loop is not None:
            return
        time.sleep(0.05)
    raise AssertionError("the page never opened its live connection to the app")


def _redraw(page, slug):
    """Send "state" as a saved score does, and wait for the rebuilt card."""
    page.locator(".slurbar").evaluate("el => { el.dataset.beforeRedraw = '1'; }")
    _wait_for_page_connection(slug)
    server.hub.emit(slug, {"type": "state"})
    page.wait_for_function(
        "() => document.querySelector('.slurbar')"
        " && !document.querySelector('.slurbar[data-before-redraw]')",
        timeout=10000)


def test_the_picked_bar_survives_a_redraw(live, page):
    base, song = live
    errors = _open_fix(page, base, song.slug)
    _pick_bar(page, 2)

    _redraw(page, song.slug)
    expect(page.locator(".slurbar")).to_have_value("2")
    expect(page.locator(".slurfix .slurnote")).to_have_count(3)
    expect(page.locator(".slursave")).to_be_enabled()
    assert not errors, f"the panel raised: {errors}"


def test_the_chosen_notes_and_reason_survive_a_redraw_and_are_recorded(live, page):
    base, song = live
    _open_fix(page, base, song.slug)
    _pick_bar(page, 2)
    page.locator(".slurfrom").select_option("1")
    page.locator(".slurto").select_option("2")
    page.locator(".slurwhy").fill(WHY)

    _redraw(page, song.slug)
    expect(page.locator(".slurfix .slurnote")).to_have_count(3)
    expect(page.locator(".slurfrom")).to_have_value("1")
    expect(page.locator(".slurto")).to_have_value("2")
    expect(page.locator(".slurwhy")).to_have_value(WHY)

    page.locator(".slursave").click()
    page.wait_for_selector("text=1 slur(s) recorded")
    assert _fixes(song) == [
        {"kind": "slur", "staff": 1, "measure": 2, "index": 1, "span": 1, "why": WHY}]


def test_recording_a_slur_lets_the_kept_choices_go(live, page):
    base, song = live
    _open_fix(page, base, song.slug)
    _pick_bar(page, 2)
    page.locator(".slurfrom").select_option("1")
    page.locator(".slurto").select_option("2")
    page.locator(".slurwhy").fill(WHY)
    page.locator(".slursave").click()
    page.wait_for_selector("text=1 slur(s) recorded")

    _redraw(page, song.slug)
    expect(page.locator(".slurwhy")).to_have_value("")
    expect(page.locator(".slurbar")).to_have_value("1")


def test_opening_the_song_again_starts_the_card_clean(live, page):
    base, song = live
    _open_fix(page, base, song.slug)
    _pick_bar(page, 2)
    page.locator(".slurwhy").fill(WHY)

    page.evaluate("location.hash = '#/'")        # back to the library
    expect(page.locator(".slurfix")).to_have_count(0)
    page.evaluate(f"location.hash = '#/song/{song.slug}'")
    page.wait_for_selector(".stagebar")
    page.locator(".stagebar .step", has_text="Fix").first.click()
    page.wait_for_selector(".slurfix .slurnote")
    expect(page.locator(".slurbar")).to_have_value("1")
    expect(page.locator(".slurwhy")).to_have_value("")
