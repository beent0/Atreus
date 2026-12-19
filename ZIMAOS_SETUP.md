# Running Atreus on ZimaOS (or any Docker host)

## Install
Put `docker-compose.yml` in a folder and run:

```sh
docker compose pull && docker compose up -d
```

Open `http://<server-ip>:8000`. There is no login: keep the port off the internet.

Tasks are Markdown files in `./data/vault`, which you can open in Obsidian. Settings, backups and templates are also under `./data`; copy that folder to back up the server.

## Update
```sh
docker compose pull && docker compose up -d
```

## AI assistant (optional)
Run Ollama on the host with `OLLAMA_HOST=0.0.0.0`, then set the Ollama URL in Settings to `http://host.docker.internal:11434`.

## Moving from CouchDB
Do this once. CouchDB is only read, so keep it until you are happy with the result.

1. Stop automatic updates (for example the `update-zimaos.sh` cron job).
2. Keep CouchDB running and stop only the app: `docker stop atreus`.
3. Save the old backups, which the old container holds: `docker cp atreus:/app/backups ./old-backups`.
4. Replace your compose file with the new `docker-compose.yml`, then:
   ```sh
   docker compose pull
   docker compose run --rm atreus python -m backend.migrate_couchdb http://USER:PASSWORD@host.docker.internal:5984 /data
   ```
5. Read the output. It lists anything Markdown could not hold exactly; the originals are in `./data/couchdb-export.json`.
6. `docker compose up -d`, then check your tasks.
7. When satisfied, remove the CouchDB container and its data.
