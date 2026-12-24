"""In a real browser: a click on another site's page must not land in the app."""
ELSEWHERE = "http://localhost:81"
DECOY = """<!doctype html><button style="position:absolute; left:0; top:0">Win a prize</button>
<iframe src="{url}" style="position:absolute; left:0; top:0; width:1200px; height:700px; opacity:0.01"></iframe>"""


def test_a_click_on_another_site_does_not_tick_a_task(browser, server):
    context = browser.new_context(service_workers="block")
    try:
        context.grant_permissions(["local-network-access"], origin=ELSEWHERE)
        context.route(f"{ELSEWHERE}/**", lambda route: route.fulfill(
            body=DECOY.format(url=server.url), content_type="text/html"))
        page = context.new_page()
        page.goto(ELSEWHERE + "/")
        page.wait_for_timeout(1500)  # long enough for the app to load, were it let in
        checkbox = page.frames[1].locator(".task-checkbox").first
        if checkbox.count():
            box = checkbox.bounding_box()
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.wait_for_timeout(7000)  # past Undo, when the change is sent
        assert "- [ ] Water the plants" in (server.vault / "Inbox.md").read_text()
        assert not checkbox.count()
    finally:
        context.close()
