---
level: 3
tags: [architecture]
sources:
  - backend/main.py
  - backend/routes/
  - backend/origins.py
  - backend/auth.py
  - backend/google_auth.py
  - frontend/auth.js
---

# API

JSON over HTTP under `/api`, plus one WebSocket at `/ws`. Without a password or Google sign-in there is **no authentication**: anyone who can reach port 8000 has access to everything but the Ollama address ([[Settings and Activity#Settings]], [[API#Sign-in]]). Web pages from other origins are kept out ([[API#Origins]]).

| Group | Detail |
| --- | --- |
| Tasks, archive, projects, sections | [[Task and Project Routes]] |
| Changes made offline | [[Offline Change Routes]] |
| A phone that shares its tasks (`/api/copies`, `/api/phone-sync`) | [[Phone and Server]] |
| Backups, templates | [[Backups and Templates]] |
| Settings, stats, activity | [[Settings and Activity]] |
| The Year | [[Year Note#Routes]] |
| The logbook | [[Logbook Note#Routes]] |
| `/api/calendar-feed`, `/calendar/{token}.ics` | [[Calendar Feed]] |
| `POST /api/assistant/chat`, `POST /api/assistant/actions` | [[Assistant]] |
| `/api/older-lines` | [[Task Line Format#When the vault cannot be written]] |
| `/ws` | [[Sync]] |

## Sign-in
`ATREUS_PASSWORD` turns the login on. `backend/auth.py` then answers 401 (the socket: 1008) to `/api/…`, `/ws`, `/docs`, `/redoc` and `/openapi.json` without a session. The app's files and `/api/auth/…` stay open, and so does the calendar feed, which has its own token ([[Calendar Feed#Access]]).

| Route | Purpose |
| --- | --- |
| `GET /api/auth/status` | `{required, signed_in}` |
| `POST /api/auth/login` | `{password}` to `{token}` and an HttpOnly, SameSite=Lax cookie (Secure over https); 429 after 5 wrong ones in a minute from one address, which holds off the right one too (behind a proxy whose forwarded address is not trusted, that is everyone) |
| `POST /api/auth/logout` | Ends the session |

- A session lasts 90 days. The settings database, which backups include, keeps only the token's hash and a mark of the password keyed by the token, so a new password signs every device out and a backup gives nothing to guess it against.
- The web app on the server's own address uses the cookie. The Android app, on another origin, keeps the token (`atreus_token`), sends it as a bearer (`frontend/auth.js` wraps `fetch`) and offers it to the socket as a subprotocol, so that it is not written in an address.
- Signing in again with a form open keeps the form; the app's sign-in screen can also drop the server address.
- Signing out needs the server's confirmation, as only it can end the session. Without it the web app stays signed in, and the Android app asks whether to forget the token on this device only, which leaves the session open on the server until it expires.
- Over plain http the password and token cross the network as sent: use a VPN or TLS.

### Google
Offered only with all of `ATREUS_GOOGLE_CLIENT_ID`, `ATREUS_GOOGLE_CLIENT_SECRET` (the host's own "Web application" client), `ATREUS_ALLOWED_EMAILS` (comma separated) and `ATREUS_PUBLIC_URL` (the https address; Google takes plain http only for localhost). Setting any one of them closes the server, so a mistake in another leaves it shut and not open; the start-up log names what is missing. The client's authorised redirect URI is `<public url>/api/auth/google/callback`.

`GET /api/auth/google/start` sends the browser to Google (state, nonce and PKCE, kept in a signed ten-minute cookie, not on the server) after moving it to the public address if it came by another. The callback accepts a verified address on the list and starts a session in `google_sessions`; anything else returns to `/?signin=not-allowed` or `failed`. Removing an address signs it out. The ID token comes straight from Google over TLS, so its signature is not checked.

In the Android app, where Google refuses a web view, the button leaves for the phone's browser with `start?app=<challenge>` (PKCE: the app keeps the verifier). The callback then starts no session: it shows a page whose button opens `atreus://signed-in?code=…`, a two-minute signed code. The app trades it at `POST /api/auth/google/app-token` with its verifier, once, for a bearer token. So another app that catches the link of a sign-in Atreus started gets nothing. It does not stop an app on the phone from starting one of its own, which is why the page asks before handing over. Give the app the https address: over plain http the token crosses the network as sent.

## Origins
`backend/origins.py` limits what other websites can do through a visitor's browser.

### Host names
Every request, the socket included, gets 403 (1008) unless its `Host` names an IP address, `localhost`, a `*.ts.net` name, or the host of an `ATREUS_ALLOWED_ORIGINS` entry or of `ATREUS_PUBLIC_URL`; the port is not compared. Otherwise anyone could point a domain of their own at the server, and a page on it would have the same origin as its requests. A request with no `Host` is allowed: browsers always send one. The refusal says what to set. The tests add `testserver` to `LOCAL_NAMES`.

### Allowed origins
An `Origin` is allowed when:

| Case | Rule |
| --- | --- |
| The app this server serves | Host and port match the `Host` header (scheme ignored, so a TLS proxy that keeps `Host` works), or the browser sends `Sec-Fetch-Site: same-origin` |
| Android app ([[Android]]) | `http://localhost`, `https://localhost`, `capacitor://localhost` |
| `ATREUS_ALLOWED_ORIGINS` | Listed: comma-separated full origins such as `https://tasks.example.com`; `*` is not a wildcard |

- A request other than `GET`, `HEAD` or `OPTIONS` from any other origin gets 403, and a WebSocket is refused before it is accepted (1008). This covers requests a browser sends without a preflight.
- CORS headers go only to the Android and listed origins.
- A request with no `Origin` (curl, scripts) is allowed.
- Pages, files and API answers carry `Content-Security-Policy: frame-ancestors 'self'` plus the listed origins that are plain `http(s)://name:port` (no wildcard, path or non-ASCII name), so another website cannot show the app in a hidden frame and have the visitor click in it. Refusals, preflights and unhandled 500s go without it; they hold nothing to click. A dashboard at another address or port that embeds Atreus must be in `ATREUS_ALLOWED_ORIGINS`, which also lets its pages call the API.

Limits:
- A `*.ts.net` name is trusted whoever's tailnet it is on.
- Any page served from `localhost` on port 80 or 443 of the visitor's own machine is taken for the Android app.

Up: [[Backend]]
