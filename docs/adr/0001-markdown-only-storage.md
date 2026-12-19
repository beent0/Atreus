# Store everything in Markdown and SQLite

CouchDB is removed. Tasks, projects and sections are Markdown files in the vault; settings and the activity log are in SQLite.

Atreus has one user and nothing else used the database. CouchDB mode had to repeat every storage function and still lacked backup restore, templates, live refresh and assistant task creation.

`backend/migrate_couchdb.py` moves an existing database over. The app refuses to start while `COUCHDB_URL` is set, so it cannot show an empty vault in place of unmigrated tasks.
