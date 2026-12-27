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
| `tests/unit/` | Markdown parser and storage; quick add, filters and dates in the frontend | pytest, `node --test tests/unit/*.test.js` |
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

GitHub runs all of it, plus the notes checker's tests (`python -m unittest discover -s scripts`), on every pull request, on `main`, and again before a release, which stops if any of it fails (see [[Docker]]).

The browser tests take about ten minutes one at a time, so GitHub runs them in four processes, one per core of its runner: `pytest tests/e2e -n 4` (`pytest-xdist`). The same command works locally.

## Rules
- A bug fix adds a regression test named for its issue.
- A known, unfixed bug has a test marked `xfail(strict=True, raises=AssertionError)`. In Node, the test asserts the wrong result. Either fails once the bug is fixed: update it with the fix.
- Tests use temporary folders (`tests/conftest.py`, `tests/e2e/serve.py`), never the real vault or backups.
- Browser tests run in parallel, so each has its own server. The `server_socket` fixture holds the port from before the server starts; a test that needs the port early takes it from there.
- No two test files share a name, whatever their folders, or plain `pytest` stops with "import file mismatch".
- A test must pass on a busy machine. Wait for a condition, not for a number of seconds. Set a setting on the server, not only in the page, where a sync that answers late would undo it. Where the app itself gives up after a time, install the page clock and pause it.
- Playwright leaves an event loop running in the main thread, so a test that needs `asyncio.run` calls it in another thread.
- A drag test turns motion off and blocks `/ws` (`tests/e2e/test_changes_in_a_row.py`).
- The CouchDB migration is tested on sample documents, not against a real server.

Related: [[Backend]], [[Frontend]]

Up: [[Workflow]]
