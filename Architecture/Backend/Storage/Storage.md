---
level: 3
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/note.py
  - backend/main.py
  - backend/migrate_couchdb.py
  - backend/activity_db.py
  - docker-compose.yml
---

# Storage

`backend/vault_parser.py` reads and writes tasks, projects and sections as Markdown ([[Markdown Storage]]), each note through the model in `backend/note.py`. `backend/year_plan.py` keeps the plan of each year in a note of its own ([[Year Note]]), and `backend/logbook.py` the entries of each year ([[Logbook Note]]). `backend/activity_db.py` keeps settings and the activity log in SQLite ([[Settings and Activity]]), and `backend/deleted.py` what was deleted lately beside them ([[Deleted Tasks]]).

`backend/migrate_couchdb.py` moves a database from the removed CouchDB mode into both: `python -m backend.migrate_couchdb SOURCE DATA_DIR`, where `SOURCE` is a URL, export file or CouchDB backup zip. It only reads from CouchDB, keeps a raw copy in `couchdb-export.json`, reads back every task and lists differences, marks the vault as converted ([[Task Line Format#The record]]), and refuses a vault that holds anything but an empty Inbox. The app refuses to start while `COUCHDB_URL` is set. Why: `docs/adr/0001-markdown-only-storage.md`.

Up: [[Backend]]
