---
level: 3
tags: [architecture]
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
- Neither mounts a volume for the app, so `backups/` and `templates/` are lost when the container is recreated.

Up: [[Deployment]]
