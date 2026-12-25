"""Sections are listed in the order of the note, whatever their names (#212)."""


def test_a_section_named_with_a_number_keeps_its_place(server, open_page):
    (server.vault / "Work.md").write_text(
        "## Tasks\n- [ ] Plan ^plan01\n\n## Later\n\n## 2027\n- [ ] Climb ^clim01\n\n## 2026\n")
    page = open_page()
    page.click('.project-item[data-project="Work"]')
    page.locator('.section-block[data-section="2026"]').wait_for()
    names = page.locator(".section-block").evaluate_all("blocks => blocks.map(b => b.dataset.section)")
    assert [name for name in names if name not in ("Default", "Tasks")] == ["Later", "2027", "2026"]
    assert names[0] in ("Default", "Tasks")
