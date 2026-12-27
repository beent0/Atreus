"""An emoji shared from another app is marked as text, and no conversion reads it (#325)."""
from backend.field_markers import convert_line

J = "\u2060"  # put before it by literalTitle in frontend/share.js


def test_a_marked_emoji_is_not_converted():
    for emoji in ("✅ 2020-01-01", "📅 2020-01-01", "⏰ 2020-01-01", "🚨\ufe0f 10:00", "⭐", "🔵", "🔁 every day"):
        line = f"- [ ] read {J}{emoji} ^abc123"
        assert convert_line(line) == line


def test_a_marked_emoji_stays_beside_one_that_is_converted():
    assert convert_line(f"- [ ] {J}⭐ {J}⏰ read ⭐ 📅 2026-01-02 ^abc123") \
        == f"- [ ] {J}⭐ {J}⏰ read [due:: 2026-01-02] [priority:: 2] ^abc123"
