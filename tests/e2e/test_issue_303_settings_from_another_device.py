"""Settings changed on another device are picked up, and Save does not revert them (#303)."""
import json
import urllib.request

from playwright.sync_api import expect


def settings(server, **changes):
    url = server.url + "/api/settings"
    current = json.load(urllib.request.urlopen(url))
    if changes:
        urllib.request.urlopen(urllib.request.Request(
            url, data=json.dumps({**current, **changes}).encode(),
            headers={"Content-Type": "application/json"}))
    return current


def test_another_devices_choice_holds(page, server):
    settings(server, auto_archive_completed=False)
    page.wait_for_function("state.settings.auto_archive_completed === false")
    page.evaluate("switchView('settings')")
    expect(page.locator("#setting-archive-behavior")).to_have_value("false")
    page.locator("#setting-week-start").select_option("sunday")
    page.locator("#settings-form [type=submit]").click()
    page.wait_for_function("state.settings.week_start === 'sunday'")
    page.wait_for_timeout(500)
    assert settings(server)["auto_archive_completed"] is False


def test_an_open_form_takes_a_change_but_keeps_what_was_typed(page, server):
    page.evaluate("switchView('settings')")
    page.locator("#setting-week-start").select_option("sunday")
    settings(server, auto_archive_completed=False)
    expect(page.locator("#setting-archive-behavior")).to_have_value("false")
    expect(page.locator("#setting-week-start")).to_have_value("sunday")
