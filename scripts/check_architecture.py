"""Check the Architecture notes and list the ones a change affects.

    python3 scripts/check_architecture.py          # broken links, orphans, missing sources
    python3 scripts/check_architecture.py main     # also: notes to re-read for the diff since main
"""
import re
import subprocess
import sys
from pathlib import Path

LINK = re.compile(r"\[\[([^\]|#\\]+)")


def notes(root):
    return sorted((root / "Architecture").rglob("*.md"))


def sources(text):
    """Paths listed under `sources:` in the frontmatter. A trailing / means a folder."""
    frontmatter = re.match(r"---\n(.*?\n)---\n", text, re.S)
    block = frontmatter and re.search(r"^sources:\n((?:  - .+\n)+)", frontmatter[1], re.M)
    return re.findall(r"  - (.+)", block[1]) if block else []


def problems(root):
    found, linked = [], set()
    files = notes(root)
    names = [f.stem for f in files]
    for file in files:
        text = file.read_text(encoding="utf-8")
        where = file.relative_to(root)
        for target in LINK.findall(text):
            if target not in names:
                found.append(f"{where}: broken link [[{target}]]")
            elif target != file.stem:
                linked.add(target)
        found += [f"{where}: missing source {s}" for s in sources(text) if not (root / s).exists()]
    for file in files:
        where = file.relative_to(root)
        if names.count(file.stem) > 1:
            found.append(f"{where}: duplicate note name")
        if file.stem not in linked:
            found.append(f"{where}: nothing links here")
    return found


def affected(root, changed):
    return [
        str(file.relative_to(root))
        for file in notes(root)
        if any(
            path == s or (s.endswith("/") and path.startswith(s))
            for s in sources(file.read_text(encoding="utf-8"))
            for path in changed
        )
    ]


def main():
    root = Path(__file__).resolve().parent.parent
    if len(sys.argv) > 1:
        diff = subprocess.run(
            ["git", "-C", str(root), "diff", "--name-only", "--merge-base", sys.argv[1]],
            check=True, capture_output=True, text=True,
        )
        print("Notes to re-read:", *affected(root, diff.stdout.splitlines()) or ["none"], sep="\n  ")
    found = problems(root)
    print(*found or ["Architecture notes OK"], sep="\n")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
