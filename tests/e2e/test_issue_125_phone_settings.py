"""On a phone, the vault path has the whole row and a backup's Restore is on screen (#125)."""
from playwright.sync_api import expect


def test_the_vault_path_field_is_as_wide_as_its_neighbours(phone):
    phone.evaluate("switchView('settings')")
    path = phone.locator("#setting-vault-path")
    expect(path).to_be_visible()
    assert path.bounding_box()["width"] == phone.locator("#setting-ollama-url").bounding_box()["width"]


def test_every_part_of_a_backup_is_on_screen(phone):
    phone.evaluate("fetch('/api/backups', {method: 'POST'})")
    phone.evaluate("switchView('backups')")
    row = phone.locator("#backup-list-rows tr").first
    expect(row).to_be_visible()
    button = row.get_by_role("button", name="Restore Vault")
    box = button.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 412 and round(box["height"]) >= 44
    assert phone.locator(".backup-list-container").evaluate("el => el.scrollWidth <= el.clientWidth")
    expect(row).to_contain_text("KB")
    expect(row).to_contain_text(".zip")
