"""Turn a release tag into the Android versionCode.

    python3 scripts/release_version.py v1.2.3     # 1002003
"""
import re
import sys

PART = r"(0|[1-9][0-9]{0,2})"
TAG = re.compile(rf"v{PART}\.{PART}\.{PART}")


def version_code(tag):
    """vMAJOR.MINOR.PATCH as one number that grows with the version. Each part is at most 999."""
    match = TAG.fullmatch(tag)
    code = match and int(match[1]) * 1_000_000 + int(match[2]) * 1_000 + int(match[3])
    if not code:
        raise ValueError(f"not a release tag (vMAJOR.MINOR.PATCH, from v0.0.1): {tag!r}")
    return code


if __name__ == "__main__":
    try:
        print(version_code(sys.argv[1]))
    except ValueError as error:
        sys.exit(str(error))
