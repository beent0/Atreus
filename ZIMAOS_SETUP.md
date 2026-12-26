# Running Atreus on ZimaOS (or any Docker host)

## Install
In a new folder, download `docker-compose.yml`:

```sh
curl -LO https://raw.githubusercontent.com/beent0/Atreus/main/docker-compose.yml
```

Beside it, make a file named `.env` with your timezone and a password. Keep the single quotes, and use no `'` in the password:

```sh
TZ=Europe/Lisbon
ATREUS_PASSWORD='a long password'
```

The timezone decides which day it is for completions, repeats and the assistant; without it, UTC is used. Then start Atreus and open `http://<server-ip>:8000`:

```sh
docker compose pull && docker compose up -d
```

To open it by a name instead, such as `http://zimaboard.local:8000`, list the name first (see [Names and reverse proxy](#names-reverse-proxy-and-other-origins)).

Tasks are Markdown files in `./data/vault`, which you can open in Obsidian. Settings, backups and templates are also under `./data`. To back up the server, run `docker compose stop`, copy `data`, `.env` and `docker-compose.yml` to another disk, then run `docker compose start`. The zips on the Backups page are on the same disk, and leave out templates.

## Require signing in
Without a password or Google sign-in, anyone who can reach the server can read and change your tasks. After any change to `.env`, run `docker compose up -d`; `docker compose restart` does not read it.

**Check that it works:** open Atreus in a private window. It must ask you to sign in. If it does not, your `docker-compose.yml` is from before v1.2.0 and ignores these settings: keep a copy of it, download it again as above, put your own changes back and run `docker compose up -d`.

Changing the password signs out every device that used it. After five wrong tries in a minute, wait a minute.

To sign in with Google, with or without a password as well, set all four of these in `.env`:

```sh
ATREUS_GOOGLE_CLIENT_ID='…'
ATREUS_GOOGLE_CLIENT_SECRET='…'
ATREUS_ALLOWED_EMAILS='you@gmail.com,someone@gmail.com'
ATREUS_PUBLIC_URL='https://tasks.example.com'
```
The first two come from an OAuth client of the type "Web application", which you create in the [Google Cloud console](https://console.cloud.google.com/apis/credentials). Give it the redirect URI `https://tasks.example.com/api/auth/google/callback`, with your own address. If one of the four is missing, Google sign-in is off but the server still asks for a sign-in: open the page once, and `docker compose logs atreus` names what is missing.

### Away from home
Never open port 8000 to the internet, and do not count on a firewall such as ufw to close it: Docker can open its ports past it. Use a VPN such as Tailscale, or a sign-in together with an `https` address, which `tailscale serve 8000` gives you inside your Tailscale network. Over plain `http`, others on the way can read the password.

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

## Names, reverse proxy and other origins
Other websites cannot change your tasks through your browser.

Atreus answers to an IP address, `localhost` and Tailscale's `*.ts.net` names without setup, and to the name in `ATREUS_PUBLIC_URL`. **Any other name must be listed**, such as `zimaboard.local`, a bare host name such as `nas`, or your own domain behind a reverse proxy. This goes for the web app, the Android app, calendar subscriptions and scripts alike; otherwise they get a 403 error. Put the address in `.env`:

```sh
ATREUS_ALLOWED_ORIGINS='http://zimaboard.local:8000,https://tasks.example.com'
```

Separate several with commas, each with its `http://` or `https://`, then run `docker compose up -d`. Your `docker-compose.yml` must pass it on: an update does not change that file, so if it has no `ATREUS_ALLOWED_ORIGINS` line, add `- ATREUS_ALLOWED_ORIGINS=${ATREUS_ALLOWED_ORIGINS:-}` under `environment`. The browser shows which setting to use when it is refused; the Android app only says it cannot reach the server.

A reverse proxy must pass the `Host` header through (in nginx, `proxy_set_header Host $http_host;`, plus the usual `Upgrade` and `Connection` headers for `/ws`). If it cannot, list both the address the browser shows and the one the proxy sends (such as `http://atreus:8000`). If you open the app from one address and set its server URL in Settings to another, list both too. Without this, saving can fail with a 403 error and live updates stop. This is not a login.

A dashboard at another address or port that shows Atreus inside its own page must be listed there too, with its port; otherwise the browser leaves that frame empty. Listing it also lets its pages read and change your tasks, so list only one you trust.

## Update
Update the server first, then the Android app: a newer app may not be able to save Settings on an older server.

```sh
docker compose pull && docker compose up -d
```
**If you reach Atreus by a name** other than `localhost` or a `*.ts.net` one, [list it](#names-reverse-proxy-and-other-origins) when you update, or it is refused.

Task lines from older versions, which marked dates and priorities with emoji, are rewritten as `[due:: …]` and the like at the first start, after the vault is zipped to a `pre_fields_backup_…` in Backups. Update the Android app too. If something could not be converted, the app says so at the top. While it says it is read-only, do not edit notes in Obsidian.

Keep the same `TZ` across the update, and one `data` folder per vault: it remembers what was done to the vault it was used with.

If dates still show as emoji in titles, stop Atreus, delete `data/vault/.atreus-fields` and start it:
```sh
docker compose stop
rm data/vault/.atreus-fields   # with sudo if the files are root's
docker compose start
```
All remaining date and priority emoji become fields, including ones you typed as text.

An address set in Settings on an install without sign-in is no longer used: if `docker-compose.yml` has no `OLLAMA_URL` line, add `- OLLAMA_URL=${OLLAMA_URL:-}` under `environment`, then set the address in `.env` (see [AI assistant](#ai-assistant-optional)).

`latest` is the newest release. To stay on one, replace `latest` in `docker-compose.yml` with its tag from the [releases page](https://github.com/beent0/Atreus/releases). Tags with `testing` have only an Android app, no Docker image. An older version may not read everything a newer one wrote, so copy `./data` before changing versions.

`update-zimaos.sh` is another way to update, for a server that runs from a Git checkout. It installs every change on `main`, released or not. If a step fails it says which and exits with an error; a build that failed is tried again on the next run. Do not change such a server to `latest` until a release newer than its checkout is out: `main` may already have rewritten your task lines in a way that an older release, such as v1.2.0, cannot fully read.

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
Run Ollama on the host with `OLLAMA_HOST=0.0.0.0`, then put `OLLAMA_URL=http://host.docker.internal:11434` in a `.env` file beside `docker-compose.yml`, and run `docker compose up -d`. Ollama then answers your whole network without a password, so let the host's firewall accept port 11434 from Docker's networks only: closed to everyone, it shuts Atreus out too. If Ollama itself runs in Docker, ufw does not guard a port it publishes.

Download a model with `ollama pull llama3`, or another and name it in Settings.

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

Atreus does not read that folder. **Using what is in it replaces all your current tasks and settings with the old ones.** To do so (with `sudo` if root owns the files):

1. `docker compose stop`
2. Move `data/vault` and `data/activity.db` out of `data`, and keep them: they are your way back.
3. Move `vault` and `activity.db` from `data/recovered` into `data`.
4. `docker compose start`, then sign in again.
