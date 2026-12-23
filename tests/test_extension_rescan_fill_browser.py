"""Rescan after Fill: on a page Fill was pressed on, Rescan puts in what it finds still empty; with no Fill pressed it
only reads. The first Fill may have left an answer out (a resume that could not be matched yet), and the second
press was the person's to remember."""

# ruff: noqa: F811  (the e2e fixtures are imported, then named as the test's arguments)
from __future__ import annotations

from tests.test_extension_e2e import ext, harness, open_form, panels, pw, stack, start_panel  # noqa: F401 (fixtures)


def test_rescan_fills_what_is_left_only_after_fill_was_pressed_on_the_page(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    try:
        panel = start_panel(stack, panels, url)  # Fill this application
        assert page.input_value("#fn") == "Jordan"
        page.fill("#fn", "")  # something the first Fill left out
        panel.click("#rescan")
        harness.wait_until(lambda: page.input_value("#fn") == "Jordan", 15, "Rescan to fill what was left")
        assert page.evaluate("window.__submits") == 0 and stack.server.submitted == []

        # a panel opened afresh on the same page has pressed nothing: its Rescan only reads
        look = harness.side_panel(stack, url)
        panels.append(look)
        look.wait_for_selector("#scan", timeout=15000)
        page.fill("#fn", "")
        look.evaluate("() => scan(true)")
        look.wait_for_selector("#fill", timeout=20000)  # offered, not pressed
        page.wait_for_timeout(500)
        assert page.input_value("#fn") == ""
    finally:
        page.close()
