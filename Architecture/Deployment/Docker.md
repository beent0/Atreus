---
level: 3
tags: [architecture]
sources:
  - Dockerfile
  - docker-compose.yml
  - ZIMAOS_SETUP.md
  - update-zimaos.sh
  - .github/workflows/docker-publish.yml
---

# Docker

`Dockerfile` copies `backend/` and `frontend/` onto `python:3.11-slim`.

`docker-compose.yml` is the only Compose file. It names `ghcr.io/beent0/atreus:latest` and can also build the checkout.

| On the host | Holds |
| --- | --- |
| `./data/vault` | Tasks (`OBSIDIAN_VAULT_PATH`) |
| `./data/activity.db` | Settings and activity (`ATREUS_DB_PATH`) |
| `./data/backups`, `./data/templates` | Mounted over `/app/backups`, `/app/templates` |

## Release
A push to `main` builds and publishes `latest` (`.github/workflows/docker-publish.yml`). Update with `docker compose pull && docker compose up -d`; `update-zimaos.sh` instead pulls `main` and rebuilds on the server. Setup guide: `ZIMAOS_SETUP.md`.

## Watch out
- The app has no login (see [[API]]).

Related: [[Storage]], [[Backups and Templates]]

Up: [[Deployment]]
