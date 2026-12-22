"""Turn a release tag into the Android versionCode.

    python3 scripts/release_version.py v1.2.3            # 1002003
    python3 scripts/release_version.py v1.2.0-testing.1  # 1001901
"""
import re
import sys

PART = r"(0|[1-9][0-9]{0,2})"
TAG = re.compile(rf"v{PART}\.{PART}\.{PART}")
TESTING = re.compile(rf"(v{PART}\.(?!0\.){PART}\.0)-testing\.([1-9][0-9]?)")


def version_code(tag):
    """vMAJOR.MINOR.PATCH as one number that grows with the version. Each part is at most 999.

    A testing build of the next minor version, v1.2.0-testing.1 to .99, comes after every v1.1
    release up to v1.1.900 and before v1.2.0, so each installs over the one before."""
    testing = TESTING.fullmatch(tag)
    if testing:
        return version_code(testing[1]) - 100 + int(testing[4])
    match = TAG.fullmatch(tag)
    code = match and int(match[1]) * 1_000_000 + int(match[2]) * 1_000 + int(match[3])
    if not code:
        raise ValueError(f"not a release tag (vMAJOR.MINOR.PATCH, from v0.0.1, or vMAJOR.MINOR.0-testing.N): {tag!r}")
    return code


if __name__ == "__main__":
    try:
        print(version_code(sys.argv[1]))
    except ValueError as error:
        sys.exit(str(error))
