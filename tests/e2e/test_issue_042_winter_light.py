"""One theme, served entirely by the app (#42, #32, #33, #37, #38)."""
import pytest
from playwright.sync_api import expect

from test_app import row
from test_issue_015_contrast import contrast, rgb_colors

VIEWS = ["inbox", "today", "upcoming", "calendar", "matrix", "workload",
         "filters", "analytics", "backups", "settings"]


def fill_vault(page, server):
    today = page.evaluate("getTodayISO()")
    lines = "".join(
        f"- [ ] Task p{p} {mark} #home [due:: {today}] ^prio{p}\n"
        for p, mark in [(1, "[priority:: 1]"), (2, "[priority:: 2]"), (3, "[priority:: 3]"), (4, "")])
    (server.vault / "Inbox.md").write_text(f"## Tasks\n{lines}")
    page.reload()
    # The row is drawn once the app has opened its first view, so a later switchView holds.
    expect(row(page, "Task p4")).to_be_visible()


def test_there_is_no_theme_picker(phone):
    phone.evaluate("switchView('settings')")
    expect(phone.locator("#setting-week-start")).to_be_visible()
    expect(phone.locator(".theme-option")).to_have_count(0)
    expect(phone.get_by_text("Theme")).to_have_count(0)


def test_nothing_is_loaded_from_another_host(open_page, server, browser):
    page = open_page(viewport={"width": 412, "height": 915})
    external = []
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(server.url) else None)
    page.reload()
    expect(row(page, "Water the plants")).to_be_visible()
    loaded = page.evaluate("""async () => {
        const wanted = ['400 16px Marcellus', '400 16px Figtree', '400 16px "Noto Sans Runic"',
                        '900 16px "Font Awesome 6 Free"'];
        const faces = await Promise.all(wanted.map((f, i) => document.fonts.load(f, i == 2 ? 'ᚠ' : 'a')));
        return faces.map(f => f.length > 0 && f.every(face => face.status === 'loaded'));
    }""")
    assert loaded == [True] * 4
    assert external == []


def test_priority_has_its_own_mark_and_a_name(phone, server):
    fill_vault(phone, server)
    looks, names = [], []
    for priority in (1, 2, 3, 4):
        box = row(phone, f"Task p{priority}").first.locator(".task-checkbox")
        looks.append(box.evaluate("""b => { const s = getComputedStyle(b, '::before');
            return [s.backgroundColor, s.backgroundImage, s.boxShadow].join(); }"""))
        names.append(box.get_attribute("aria-label"))
    assert len(set(looks)) == 4
    assert names == [
        "Complete Task p1, priority 1 (high)", "Complete Task p2, priority 2 (medium)",
        "Complete Task p3, priority 3 (low)", "Complete Task p4"]


@pytest.mark.parametrize("fixture", ["page", "phone"])
def test_no_text_is_smaller_than_12px(request, server, fixture):
    page = request.getfixturevalue(fixture)
    fill_vault(page, server)
    for view in VIEWS:
        page.evaluate("view => switchView(view)", view)
        small = page.evaluate("""() => {
            const found = [];
            for (const el of document.querySelectorAll('body *')) {
                if (el.tagName === 'I' || el.tagName === 'OPTION' || !el.checkVisibility()) continue;
                if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
                const size = parseFloat(getComputedStyle(el).fontSize);
                if (size < 12) found.push([el.className, el.textContent.trim().slice(0, 30), size]);
            }
            return found;
        }""")
        assert (view, small) == (view, [])


@pytest.mark.parametrize("surface", ["--bg-app", "--bg-card", "--bg-card-hover"])
@pytest.mark.parametrize("text", ["--text-muted", "--text-secondary", "--war-text", "--accent"])
def test_text_colours_contrast_with_every_surface(page, surface, text):
    colours = page.evaluate("""names => names.map(name => {
        const probe = document.body.appendChild(document.createElement('i'));
        probe.style.color = `var(${name})`;
        const colour = getComputedStyle(probe).color;
        probe.remove();
        return colour;
    })""", [text, surface])
    assert contrast(*[rgb_colors(c)[0] for c in colours]) >= 4.5


@pytest.mark.parametrize("selector", [".cal-task-dot[data-priority='1']", ".cal-task-dot[data-priority='2']",
                                      ".cal-task-dot[data-priority='3']", ".cal-task-dot[data-priority='4']",
                                      ".q1-badge", ".q2-badge", ".q3-badge", ".q4-badge"])
def test_chips_and_badges_are_readable(page, server, selector):
    fill_vault(page, server)
    page.evaluate("view => switchView(view)", "matrix" if "badge" in selector else "calendar")
    if "cal-" in selector:
        page.locator(".cal-more").first.click()  # a busy day shows only some of its chips
    expect(page.locator(selector).first).to_be_attached()
    # Find and read in one step: a live sync may redraw the view and detach an element held from before.
    colour, background = page.evaluate("""selector => {
        const style = getComputedStyle(document.querySelector(selector));
        return [style.color, style.backgroundColor];
    }""", selector)
    assert contrast(rgb_colors(colour)[0], rgb_colors(background)[0]) >= 4.5


@pytest.mark.parametrize("view", ["inbox", "matrix", "settings"])
@pytest.mark.parametrize("fixture", ["page", "phone"])
def test_every_header_has_the_aurora_and_a_ridge(request, fixture, view):
    page = request.getfixturevalue(fixture)
    page.evaluate("view => switchView(view)", view)
    header = page.locator(".main-header")
    assert "gradient" in header.evaluate("h => getComputedStyle(h).backgroundImage")
    ridge = page.locator(".header-ridge")
    expect(ridge).to_be_visible()
    top, ridge_box = header.bounding_box(), ridge.bounding_box()
    title = page.locator(".view-title").bounding_box()
    assert abs((ridge_box["y"] + ridge_box["height"]) - (top["y"] + top["height"])) <= 1
    assert title["y"] + title["height"] <= ridge_box["y"] + 1


def test_workload_tooltip_marks_priority_without_emoji(page, server):
    fill_vault(page, server)
    page.evaluate("switchView('workload')")
    today = page.evaluate("formatDateDMY(getTodayISO())")
    page.locator(f'.heatmap-day[title^="{today}"]').hover()
    tooltip = page.locator("#heatmap-tooltip")
    expect(tooltip.locator(".prio-mark")).to_have_count(4)
    assert not any(mark in tooltip.inner_text() for mark in "🔺🔸🔹▫")


def test_activity_log_names_the_project_with_an_icon(page):
    row(page, "Water the plants").locator(".task-checkbox").click()
    expect(row(page, "Water the plants")).to_have_count(0)
    page.evaluate("""fetch('/api/tasks', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({id: 'log01', title: 'Logged', completed: false, priority: 4, project: 'Inbox'})})""")
    expect(row(page, "Logged")).to_be_visible()
    page.evaluate("switchView('analytics')")
    entry = page.locator(".activity-log-item", has_text="Logged")
    expect(entry.locator(".fa-folder-open")).to_be_visible()
    assert "📁" not in entry.inner_text()
