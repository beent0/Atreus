---
level: 3
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/main.py
  - docker-compose.yml
  - docker-compose.prod.yml
---

# Storage

`backend/vault_parser.py` exposes one set of functions (`get_all_tasks`, `save_task`, `create_project` and so on). It defines the Markdown versions first; if `COUCHDB_URL` is set, the module rebinds those names to `couchdb_*` versions at the bottom of the file.

| | [[Markdown Storage\|Markdown]] | [[CouchDB Storage\|CouchDB]] |
| --- | --- | --- |
| Selected when | `COUCHDB_URL` unset | `COUCHDB_URL` set (both Compose files) |
| Source of truth | `.md` files | Documents |
| Backups | Zip and restore the vault | JSON export, no restore |
| Templates | Work | Do not work |
| Assistant creating tasks | Works | Fails silently |
| External edits push a refresh | Yes | No |

Code that calls a function not in the rebound list (`add_task_to_file`, `ensure_block_ids_in_file`) always uses the Markdown version.

Up: [[Backend]]
