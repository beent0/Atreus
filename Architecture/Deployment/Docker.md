---
level: 3
tags: [architecture]
sources:
  - Dockerfile
  - docker-compose.yml
  - ZIMAOS_SETUP.md
  - update-zimaos.sh
  - .github/workflows/release.yml
---

# Docker

`Dockerfile` copies `backend/` and `frontend/` onto `python:3.11-slim`, installing the versions pinned in `backend/requirements.txt`. The container runs as root by default: the files under `./data` in existing installs are root's. Compose runs it as `ATREUS_UID:ATREUS_GID` when those are set; `ZIMAOS_SETUP.md` says how to hand `./data` over first. The image itself has no other user.

`docker-compose.yml` is the only Compose file. It names `ghcr.io/beent0/atreus:latest` and can also build the checkout.

| On the host | Holds |
| --- | --- |
| `./data/vault` | Tasks (`OBSIDIAN_VAULT_PATH`) |
| `./data/activity.db` | Settings and activity (`ATREUS_DB_PATH`) |
| `./data/backups`, `./data/templates` | Mounted over `/app/backups`, `/app/templates` |

`TZ` (default `UTC`, set in `.env` or the Compose file) is the server's day for completion dates, repeats and the assistant.

## Release
Pushing a tag `vMAJOR.MINOR.PATCH` runs `.github/workflows/release.yml`:

1. The test suites ([[Testing]]).
2. The signed APK ([[Android]]). A missing signing secret or a tag that is not on `main` stops here, with nothing published.
3. The image, pushed as `ghcr.io/beent0/atreus:<tag>` and `latest`, then a GitHub Release with the APK and generated notes.

A tag `vMAJOR.MINOR.0-testing.N` (MINOR from 1, N from 1 to 99) is for trying a branch on a phone before it is merged. It may be on any branch and publishes only the signed APK, as a GitHub prerelease: no image, and `latest` stays. Its `versionCode` is just under that of the version it leads to ([[Android#Release]]).

`latest` is the tag released last, so do not tag an older version line. Merging to `main` publishes nothing. Each user updates their own machine with `docker compose pull && docker compose up -d`; `update-zimaos.sh` instead pulls `main`, released or not, and rebuilds on the server. It exits with an error when the fetch, pull or build fails; `.git/atreus-rebuild` stays until a pulled update has been built, so the next run tries again. Setup guide: `ZIMAOS_SETUP.md`.

## Watch out
- The app has no login unless `ATREUS_PASSWORD` is set (see [[API#Sign-in]]). Compose passes it through from the shell or a `.env` file.
- A name other than an IP address, `localhost` or `*.ts.net` must be in `ATREUS_ALLOWED_ORIGINS` (or be that of `ATREUS_PUBLIC_URL`), else everything gets 403. Compose passes the setting through ([[API#Host names]]).
- A reverse proxy must keep the `Host` header, or both its public origin and the address it sends must be in `ATREUS_ALLOWED_ORIGINS`, else saving fails with 403 ([[API#Allowed origins]]).

Related: [[Storage]], [[Backups and Templates]]

Up: [[Deployment]]
