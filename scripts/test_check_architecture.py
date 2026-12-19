import tempfile
import unittest
from pathlib import Path

from check_architecture import affected, problems, sources


def repo(notes, sources=("app.py",)):
    root = Path(tempfile.mkdtemp())
    for name in sources:
        (root / name).write_text("")
    for path, text in notes.items():
        file = root / "Architecture" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    return root


class CheckArchitecture(unittest.TestCase):
    def test_accepts_linked_notes(self):
        root = repo({"Architecture.md": "[[API|the api]]", "API/API.md": "---\nsources:\n  - app.py\n---\n[[Architecture]]"})
        self.assertEqual(problems(root), [])

    def test_reports_broken_link_orphan_and_missing_source(self):
        root = repo({"Architecture.md": "[[Gone]]", "Lost.md": "---\nsources:\n  - nope.py\n---\n"})
        found = "\n".join(problems(root))
        for expected in ("Gone", "Architecture.md: nothing links here", "Lost.md: nothing links here", "nope.py"):
            self.assertIn(expected, found)

    def test_lists_notes_whose_sources_changed(self):
        root = repo({"A.md": "---\nsources:\n  - app.py\n---\n", "B.md": "---\nsources:\n  - web/\n---\n"})
        self.assertEqual(affected(root, ["web/x.js"]), ["Architecture/B.md"])

    def test_reads_sources_from_frontmatter_only(self):
        note = "---\nsources:\n  - app.py\n---\n# T\n- x\n  - nested bullet\n"
        self.assertEqual(sources(note), ["app.py"])


if __name__ == "__main__":
    unittest.main()
