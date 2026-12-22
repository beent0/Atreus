"""Settings lists the released Android apps and downloads the chosen one."""
import json

import pytest
from playwright.sync_api import expect

DOWNLOADS = "https://github.com/beent0/Atreus/releases/download"
NATIVE = "window.Capacitor = {Plugins: {App: {getInfo: async () => ({version: 'v1.1.0', build: '1001000'})}}}"


def release(tag):
    return {"tag_name": tag, "draft": False, "prerelease": "testing" in tag, "published_at": "2026-12-22T00:13:25Z",
            "assets": [{"browser_download_url": f"{DOWNLOADS}/{tag}/atreus-{tag}.apk"}]}


@pytest.fixture
def settings(phone):
    phone.asked = []

    def answer(route):
        phone.asked.append(route.request.url)
        route.fulfill(status=phone.status, content_type="application/json", headers={"access-control-allow-origin": "*"},
                      body=json.dumps([release(t) for t in ("v1.2.0-testing.1", "v1.1.0", "v1.0.4")]))

    phone.status = 200
    phone.context.route("https://api.github.com/**", answer)
    phone.evaluate(NATIVE)
    phone.evaluate("setupVersions()")
    phone.evaluate("switchView('settings')")
    expect(phone.locator("#versions-installed")).to_have_text("You have v1.1.0.")
    return phone


def test_github_is_asked_only_on_request(settings):
    assert settings.asked == []
    expect(settings.locator("#versions-choice")).to_be_hidden()
    settings.click("#versions-check")
    expect(settings.locator("#versions-select option")).to_have_count(3)
    assert len(settings.asked) == 1


def test_the_chosen_version_is_the_one_downloaded(settings):
    settings.click("#versions-check")
    link = settings.locator("#versions-download")
    expect(link).to_have_attribute("href", f"{DOWNLOADS}/v1.2.0-testing.1/atreus-v1.2.0-testing.1.apk")
    settings.select_option("#versions-select", "v1.0.4")
    expect(link).to_have_attribute("href", f"{DOWNLOADS}/v1.0.4/atreus-v1.0.4.apk")
    expect(link).to_have_text("Download v1.0.4")
    expect(settings.locator("#versions-advice")).to_contain_text("uninstall Atreus")
    assert link.bounding_box()["height"] >= 44


def test_no_answer_can_be_tried_again(settings):
    settings.status = 403
    settings.click("#versions-check")
    expect(settings.locator("#versions-status")).to_contain_text("Could not get the versions")
    settings.status = 200
    settings.click("#versions-check")
    expect(settings.locator("#versions-select option")).to_have_count(3)
    expect(settings.locator("#versions-status")).to_be_empty()


def test_a_browser_has_no_version_of_its_own(page):
    page.click("#nav-settings")
    expect(page.locator("#versions-installed")).to_contain_text("your server's version")
