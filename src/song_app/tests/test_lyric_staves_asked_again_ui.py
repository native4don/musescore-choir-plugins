"""A staff lookup that failed is asked again, so the page comes back cut under each staff.

The lyric editor kept every answer to /lyric-staves, a failed one too ("no staves",
with `error`), and never asked again for that system: the page stayed one picture with
the boxes listed under it. In a full run a lookup met another at the save and failed,
which is how test_show_what_landed_swaps_the_page_for_the_bars_as_they_are failed in
the full suite and never alone.
"""
import json

import pytest
from playwright.sync_api import expect

from src.song_app.tests.test_lyric_editor_ui import (  # noqa: F401  (the same live app and Virta copy)
    _open, _png, live, song)

pytestmark = pytest.mark.browser


def test_a_failed_staff_lookup_is_asked_again(live, song, page):
    slug, _ = song
    asked = []

    def staves(route):
        asked.append(route.request.url)
        if len(asked) == 1:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(
                {"crop": None, "rows": [], "printed": None, "error": "busy for this test"}))
        else:
            route.continue_()

    page.route("**/lyric-staves/**", staves)
    page.route("**/landed/**", lambda route: route.fulfill(
        status=200, content_type="image/png", body=_png()))
    _open(page, live, slug)
    expect(page.locator(".lyedpic img")).to_have_count(1, timeout=30_000)
    expect(page.locator(".lyedslice")).to_have_count(0)

    page.get_by_role("button", name="Show what landed").click()
    expect(page.locator(".lyedpic.landed img")).to_be_visible(timeout=30_000)
    page.get_by_role("button", name="Show the page").click()
    expect(page.locator(".lyedslice")).to_have_count(2, timeout=30_000)
    assert len(asked) >= 2
