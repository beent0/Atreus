---
level: 3
tags: [architecture]
sources:
  - Dockerfile
  - docker-compose.yml
  - docker-compose.prod.yml
  - update-zimaos.sh
  - .github/workflows/docker-publish.yml
---

# Docker

`Dockerfile` copies `backend/` and `frontend/` onto `python:3.11-slim`.

| File | Runs |
| --- | --- |
| `docker-compose.yml` | Builds locally, with a CouchDB 3.3 container |
| `docker-compose.prod.yml` | `ghcr.io/beent0/atreus:latest`, against a CouchDB on the host |

## Release
A push to `main` builds and publishes `latest` (`.github/workflows/docker-publish.yml`). `update-zimaos.sh` instead pulls `main` and rebuilds on the server. Setup guide: `ZIMAOS_DOCKER_COUCHDB_SETUP.md`.

## Watch out
- Both Compose files contain the CouchDB credentials `admin:adminpassword`.
- Neither mounts a volume for the app. This matters only if `COUCHDB_URL` is removed: the vault, `backups/` and `templates/` would then be lost when the container is recreated.

Related: [[CouchDB Storage]], [[Backups and Templates]]

Up: [[Deployment]]
