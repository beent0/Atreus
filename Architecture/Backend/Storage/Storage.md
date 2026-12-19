---
level: 3
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/main.py
  - backend/migrate_couchdb.py
  - backend/activity_db.py
  - docker-compose.yml
---

# Storage

`backend/vault_parser.py` reads and writes tasks, projects and sections as Markdown ([[Markdown Storage]]). `backend/activity_db.py` keeps settings and the activity log in SQLite ([[Settings and Activity]]).

`backend/migrate_couchdb.py` moves a database from the removed CouchDB mode into both: `python -m backend.migrate_couchdb URL DATA_DIR`. It only reads from CouchDB, keeps a raw copy in `couchdb-export.json`, reads back what it wrote and lists differences, and will not write over tasks. The app refuses to start while `COUCHDB_URL` is set. Why: `docs/adr/0001-markdown-only-storage.md`.

Up: [[Backend]]
