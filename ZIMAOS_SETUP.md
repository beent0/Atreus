# Running Atreus on ZimaOS (or any Docker host)

## Install
Put `docker-compose.yml` in a folder and run:

```sh
docker compose pull && docker compose up -d
```

Open `http://<server-ip>:8000`. There is no login unless you set `ATREUS_PASSWORD` or Google sign-in: without one, keep the port off the internet.

Tasks are Markdown files in `./data/vault`, which you can open in Obsidian. Settings, backups and templates are also under `./data`; copy that folder to back up the server.

## Run as your own user (optional)
The container runs as root, so the files under `./data` belong to root. To run it as your own user instead, first make sure your `docker-compose.yml` has the `user:` line (an update pulls a new image, not a new compose file). Then, in its folder:

```sh
docker compose down
mkdir -p data/vault data/backups data/templates
sudo chown -R "$(id -u):$(id -g)" data
printf '\nATREUS_UID=%s\nATREUS_GID=%s\n' "$(id -u)" "$(id -g)" >> .env
docker compose up -d
docker compose exec atreus id   # should show your own uid
```

Create the folders before the first start: Docker makes a missing one as root, which your user cannot write to. To go back to root, remove the two lines from `.env`.

## Timezone
The server dates completions, counts repeats and tells the assistant today's date by its own clock, which in Docker is UTC. Set your timezone before starting, either in a `.env` file beside `docker-compose.yml` (`TZ=Europe/Lisbon`) or in its `environment`.

## Reverse proxy and other origins
Other websites cannot change your tasks through your browser. The app served by Atreus and the Android APK need no setup.

A reverse proxy must pass the `Host` header through (in nginx, `proxy_set_header Host $http_host;`, plus the usual `Upgrade` and `Connection` headers for `/ws`). If it cannot, or if you open the app from one address and set its server URL in Settings to another, list the address the browser shows under `environment` in `docker-compose.yml`:

```yaml
      - ATREUS_ALLOWED_ORIGINS=https://tasks.example.com
```
Separate several with commas, each with its `http://` or `https://`. Without this, saving can fail with a 403 error and live updates stop. This is not a login.

A dashboard at another address or port that shows Atreus inside its own page must be listed there too, with its port; otherwise the browser leaves that frame empty. Listing it also lets its pages read and change your tasks, so list only one you trust.

## Update
```sh
docker compose pull && docker compose up -d
```
Task lines from older versions, which marked dates and priorities with emoji, are rewritten as `[due:: …]` and the like at the first start, after the vault is zipped to a `pre_fields_…` in Backups. Update the Android app too. If something could not be converted, the app says so at the top. While it says it is read-only, do not edit notes in Obsidian.

Keep the same `TZ` ([Timezone](#timezone)) across the update, and one `data` folder per vault: it remembers what was done to the vault it was used with.

If dates still show as emoji in titles, stop Atreus, delete `data/vault/.atreus-fields` and start it:
```sh
docker compose stop
rm data/vault/.atreus-fields   # with sudo if the files are root's
docker compose start
```
All remaining date and priority emoji become fields, including ones you typed as text.

An address set in Settings on an install without sign-in is no longer used: replace your `docker-compose.yml` with the new one and set `OLLAMA_URL` (see [AI assistant](#ai-assistant-optional)).

`latest` is the newest release. To stay on one, replace `latest` in `docker-compose.yml` with its tag, such as `v1.0.0`. The Android APK of each release is on the [releases page](https://github.com/beent0/Atreus/releases).

### Go back to v1.2.0
v1.2.0 does not read all of the new task lines, so put the old ones back too. Tasks return to how they were at the update: changes made since are only in the backup that step 2 makes.

1. In `docker-compose.yml` replace `latest` with `v1.2.0`, then run `docker compose up -d` and reload the page.
2. In Backups, restore the newest one whose name starts with `pre_fields_`.
3. Put the project templates back, in the folder of `docker-compose.yml` (with `sudo` if the files are root's; skip it if there is no such folder):
   ```sh
   cp -a data/templates/.atreus-before-fields/. data/templates/
   ```

If there is no such backup, or restoring it fails, copy the notes instead of step 2. Projects made since the update stay:
```sh
docker compose stop
cp -a data/vault/.atreus-before-fields/. data/vault/
docker compose start
```
Keep the `/.` at the end: it brings a hidden file along that a later update needs. If `data/vault/Archive` is a link, also run `cp -a data/vault/.atreus-before-fields/Archive/. data/vault/Archive/`, as neither way covers it.

The newer Android app works with v1.2.0, but cannot save Settings. To update again, put `latest` back: the old lines are converted again. Where it cannot tell a date from an emoji you typed, the app asks.

## AI assistant (optional)
Run Ollama on the host with `OLLAMA_HOST=0.0.0.0`, then put `OLLAMA_URL=http://host.docker.internal:11434` in a `.env` file beside `docker-compose.yml`.

Where Atreus requires signing in and `OLLAMA_URL` is not set, the address can be set in Settings. Without sign-in it cannot, so that nobody who merely reaches the app can redirect your task data.

## Moving from CouchDB
Do this once. CouchDB is only read, so keep it until you are happy with the result.

1. **First**, stop automatic updates (for example the `update-zimaos.sh` cron job). An update before step 4 leaves the app restarting in a loop, and discards the backups inside the old container.
2. Keep CouchDB running and stop only the app: `docker stop atreus`.
3. Save the old backups, which the old container holds: `docker cp atreus:/app/backups ./old-backups`.
4. Replace your compose file with the new `docker-compose.yml`, then:
   ```sh
   docker compose pull
   docker compose run --rm atreus python -m backend.migrate_couchdb http://USER:PASSWORD@host.docker.internal:5984 /data
   ```
   Percent-encode special characters in the password (`@` is `%40`). If you set `COUCHDB_DB`, add `-e COUCHDB_DB=name` after `run`.
5. Read the output. It lists anything Markdown could not hold exactly; the originals are in `./data/couchdb-export.json`.
6. `docker compose up -d`, then check your tasks.
7. When satisfied, remove the CouchDB container and its data.

A CouchDB backup zip can be imported later the same way: put it in `./data` and give `/data/<file>.zip` in place of the URL, with a new folder such as `/data/recovered` in place of `/data`.
