---
level: 3
tags: [architecture, workflow]
sources:
  - .github/workflows/tests.yml
  - requirements-dev.txt
  - pytest.ini
---

# Testing

| Folder | Covers | Runs with |
| --- | --- | --- |
| `tests/unit/` | Markdown parser and storage; quick add, filters and dates in `app.js` | pytest, `node --test tests/unit/*.test.js` |
| `tests/integration/` | The API against a real vault and SQLite; Ollama is faked | pytest |
| `tests/regression/` | One file per fixed issue, `test_issue_NNN_….py` | pytest |
| `tests/e2e/` | Flows in headless Chromium against a real server, with CDN requests blocked | pytest |

## Setup
```sh
python3 -m venv venv && . venv/bin/activate
pip install -r requirements-dev.txt
playwright install --only-shell chromium
pytest
node --test tests/unit/*.test.js
python -m unittest discover -s scripts
```

GitHub runs all of it, plus the notes checker's tests (`python -m unittest discover -s scripts`), on every pull request and on `main`. It does not hold back the image build (see [[Docker]]).

## Rules
- A bug fix adds a regression test named for its issue.
- A known, unfixed bug has a test marked `xfail(strict=True, raises=AssertionError)`. In Node, the test asserts the wrong result. Either fails once the bug is fixed: update it with the fix.
- Tests use temporary folders (`tests/conftest.py`, `tests/e2e/serve.py`), never the real vault or backups.
- CouchDB is only tested with fakes: `tests/integration/fake_couch.py` for the API, and a mocked `requests` in the regression tests.

Related: [[Backend]], [[Frontend]]

Up: [[Workflow]]
