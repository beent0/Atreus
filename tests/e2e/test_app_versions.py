"""Settings shows the installed app version and opens the releases page (#279)."""
from playwright.sync_api import expect

RELEASES = "https://github.com/beent0/Atreus/releases"
NATIVE = "window.Capacitor = {Plugins: {App: {getInfo: async () => ({version: 'v1.1.0', build: '1001000'})}}}"


def test_one_button_opens_the_releases_page(phone):
    asked = []
    phone.context.on("request", lambda request: asked.append(request.url))
    phone.context.route("https://github.com/**", lambda route: route.fulfill(body="releases"))
    phone.evaluate("switchView('settings')")
    link = phone.get_by_role("link", name="Open releases on GitHub")
    assert link.bounding_box()["height"] >= 44
    assert not [url for url in asked if "github" in url]
    with phone.context.expect_page() as opened:
        link.press("Enter")
    opened.value.wait_for_url(RELEASES)
    expect(phone.locator("#versions-card select")).to_have_count(0)


def test_the_android_app_says_what_is_installed(phone):
    phone.evaluate(NATIVE)
    phone.evaluate("setupVersions()")
    phone.evaluate("switchView('settings')")
    expect(phone.locator("#versions-installed")).to_have_text("You have v1.1.0.")


def test_a_browser_has_no_version_of_its_own(page):
    page.click("#nav-settings")
    expect(page.locator("#versions-installed")).to_contain_text("your server's version")
