# Running Atreus on ZimaOS (or any Docker host)

## Install
In a new folder, download `docker-compose.yml` and start Atreus:

```sh
curl -LO https://raw.githubusercontent.com/beent0/Atreus/main/docker-compose.yml
docker compose pull && docker compose up -d
```

Open `http://<server-ip>:8000`. Anyone who can reach that address can read and change your tasks, until you [require signing in](#require-signing-in).

Tasks are Markdown files in `./data/vault`, which you can open in Obsidian. Settings, backups and templates are also under `./data`. To back up the server, run `docker compose stop`, copy that folder to another disk, then run `docker compose start`. The zips on the Backups page are on the same disk, and leave out templates.

## Require signing in
Put a password in a file named `.env` beside `docker-compose.yml`, in single quotes, then run `docker compose up -d`:

```sh
ATREUS_PASSWORD='a long password'
```
Changing it signs out every device that used it. After five wrong tries in a minute, wait a minute.

To sign in with Google, with or without a password as well, set all four of these in `.env`:

```sh
ATREUS_GOOGLE_CLIENT_ID='…'
ATREUS_GOOGLE_CLIENT_SECRET='…'
ATREUS_ALLOWED_EMAILS='you@gmail.com,someone@gmail.com'
ATREUS_PUBLIC_URL='https://tasks.example.com'
```
The first two come from an OAuth client of the type "Web application", which you create in the [Google Cloud console](https://console.cloud.google.com/apis/credentials). Give it the redirect URI `https://tasks.example.com/api/auth/google/callback`, with your own address. If one of the four is missing, Google sign-in is off but the server still asks for a sign-in; `docker compose logs atreus` names what is missing.

### Away from home
Never open port 8000 to the internet, and do not count on a firewall such as ufw to close it: Docker can open its ports past it. Use a VPN such as Tailscale, or a sign-in together with an `https` address. Over plain `http`, others on the way can read the password.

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
Update the server first, then the Android app: a newer app may not be able to save Settings on an older server.

```sh
docker compose pull && docker compose up -d
```
Task lines from older versions, which marked dates and priorities with emoji, are rewritten as `[due:: …]` and the like at the first start, after the vault is zipped to a `pre_fields_backup_…` in Backups. Update the Android app too.

An address set in Settings on an install without sign-in is no longer used: if `docker-compose.yml` has no `OLLAMA_URL` line, add `- OLLAMA_URL=${OLLAMA_URL:-}` under `environment`, then set the address in `.env` (see [AI assistant](#ai-assistant-optional)).

`latest` is the newest release. To stay on one, replace `latest` in `docker-compose.yml` with its tag from the releases page. An older version may not read everything a newer one wrote, so copy `./data` before changing versions. The Android APK of each release is on the [releases page](https://github.com/beent0/Atreus/releases).

`update-zimaos.sh` is another way to update, for a server that runs from a Git checkout. It installs every change on `main`, released or not.

## AI assistant (optional)
Run Ollama on the host with `OLLAMA_HOST=0.0.0.0`, then put `OLLAMA_URL=http://host.docker.internal:11434` in a `.env` file beside `docker-compose.yml`, and run `docker compose up -d`. Ollama then answers your whole network without a password, so keep port 11434 closed to other machines in the host's firewall.

Download a model with `ollama pull llama3`, or another and name it in Settings. An `OLLAMA_MODEL` added under `environment` overrides the one in Settings.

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

A CouchDB backup zip can be imported later the same way: put it in `./data` and give `/data/<file>.zip` in place of the URL, with a new folder such as `/data/recovered` in place of `/data`. Atreus does not read that folder. To use what is in it, run `docker compose stop`, move `data/vault` and `data/activity.db` somewhere else, move `vault` and `activity.db` from `data/recovered` into `data`, then run `docker compose start`.
