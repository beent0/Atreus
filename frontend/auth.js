// Sign-in (#138). A browser on the server's own address keeps the session in a cookie it cannot
// read. The Android app, on another origin, keeps the token and sends it with each request.

const TOKEN_KEY = 'atreus_token';
const plainFetch = window.fetch.bind(window);

function sessionToken() {
    return localStorage.getItem(TOKEN_KEY) || '';
}

// What the sync socket offers, so that the token is not written in the address
function socketProtocols() {
    return sessionToken() ? ['atreus', sessionToken()] : undefined;
}

// The server that is signed in to: the app on the phone has its own, beside the tasks
const signInApi = () => `${homeServer()}/api`;

// Every request to the app's own API carries the token, and a refusal asks who this is
window.fetch = async (input, options = {}) => {
    const ours = String(input).startsWith(`${API_BASE}/`);
    // While the screen shows the stored copy, a change to tasks or projects is refused like one
    // the server never got, though the server may be back already (#333)
    if (ours && state.showsCopy && (options.method || 'GET') !== 'GET'
        && /^\/(tasks|projects)\b/.test(String(input).slice(API_BASE.length))) {
        throw new TypeError('Not sent: the tasks on screen are the stored copy');
    }
    const phone = String(input).startsWith(`${ON_DEVICE}/`);
    if ((ours || (SYNC_URL && String(input).startsWith(`${SYNC_URL}/`))) && !phone && sessionToken()) {
        options = { ...options, headers: { ...options.headers, Authorization: `Bearer ${sessionToken()}` } };
    }
    const response = await (phone ? deviceFetch : plainFetch)(input, options);
    if (phone && (options.method || 'GET') !== 'GET') syncSoon();
    if (ours && response.status === 401 && !String(input).startsWith(`${API_BASE}/auth/`)) showSignIn();
    return response;
};

let signInFrom = null; // what had the focus when the screen covered it

function showSignIn() {
    const screen = document.getElementById('sign-in');
    if (!screen.hidden) return;
    signInFrom = document.activeElement;
    screen.hidden = false;
    for (const other of document.body.children) {
        if (other !== screen) other.inert = true;
    }
    document.getElementById('sign-in-password').focus();
    // Asked again here: the ways in were not learned if the server was away at start
    signInStatus().then(status => status && offerSignIn(status));
}

async function signInStatus() {
    try {
        const response = await fetch(`${signInApi()}/auth/status`, { signal: AbortSignal.timeout(8000) });
        signInKnown ||= response.status === 404; // an older server without one: no use asking again
        return response.ok ? await response.json() : null;
    } catch (err) {
        console.error("Sign-in status unknown:", err); // offline, or not Atreus
        return null;
    }
}

const SIGN_IN_REFUSALS = {
    'not-allowed': 'That Google address is not allowed here',
    failed: 'Google sign-in did not finish. Try again.',
};

// Shows the ways in that this server takes, and why the last try failed
function offerSignIn(status) {
    // A server that asks for a password only says nothing of it
    const password = status.password !== false;
    document.getElementById('sign-in-with-password').hidden = !password;
    document.getElementById('sign-in-password').required = password;
    // The app goes through the phone's browser; a page on another address has no way back
    const google = status.google && (!SERVER_URL || Boolean(appPlugin()));
    if (google && homeServer()) offerGoogleInBrowser();
    else document.getElementById('btn-sign-in-google').hidden = !google;
    document.getElementById('sign-in-none').hidden = password || google;
    const refused = new URLSearchParams(location.search).get('signin');
    if (refused) {
        document.getElementById('sign-in-error').textContent = SIGN_IN_REFUSALS[refused] || SIGN_IN_REFUSALS.failed;
        history.replaceState(history.state, '', location.pathname + location.hash);
    }
}

// The app, not a browser: Google refuses to sign anyone in inside an app's own web view
function appPlugin() {
    return window.Capacitor?.Plugins?.App;
}

const VERIFIER_KEY = 'atreus_google_verifier';
const LINK_KEY = 'atreus_google_link'; // the last one answered

function base64url(bytes) {
    return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

// The link leaves for the browser with a challenge only this app can answer
async function offerGoogleInBrowser() {
    const verifier = localStorage.getItem(VERIFIER_KEY) || base64url(crypto.getRandomValues(new Uint8Array(32)));
    localStorage.setItem(VERIFIER_KEY, verifier);
    const hashed = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
    const link = document.getElementById('btn-sign-in-google');
    link.href = `${homeServer()}/api/auth/google/start?app=${base64url(new Uint8Array(hashed))}`;
    link.target = '_blank';
    link.hidden = false;
}

// atreus://signed-in?code=…, the way back from the browser
async function returnFromGoogle(url) {
    const code = url?.startsWith('atreus://signed-in?') && new URL(url).searchParams.get('code');
    const verifier = localStorage.getItem(VERIFIER_KEY);
    // Android gives a launch link again after every reload, and both ways may bring the same one
    if (!code || !verifier || !homeServer() || localStorage.getItem(LINK_KEY) === url) return;
    localStorage.setItem(LINK_KEY, url);
    try {
        const response = await fetch(`${signInApi()}/auth/google/app-token`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code, verifier }),
        });
        const result = await response.json();
        if (!response.ok) {
            document.getElementById('sign-in-error').textContent = whyRefused(result);
            return;
        }
        localStorage.removeItem(VERIFIER_KEY);
        localStorage.setItem(TOKEN_KEY, result.token);
        location.reload();
    } catch (err) {
        console.error("Google sign-in failed:", err);
        document.getElementById('sign-in-error').textContent = 'The server did not answer';
    }
}

function hideSignIn() {
    document.getElementById('sign-in').hidden = true;
    document.getElementById('sign-in-password').value = '';
    for (const other of document.body.children) other.inert = false;
    coverPage(); // a dialog may still be open under it
    signInFrom?.focus({ preventScroll: true });
}

// The app's way out of a server whose password is not known: its own settings are covered
async function useAnotherServer() {
    if (isOnDevice()) return hideSignIn(); // the tasks are here without it
    if (!await mayLeaveServer()) return;
    // Without a token there was never a session here: what was shared is no server's yet
    if (sessionToken()) storeShares([]);
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(VERIFIER_KEY);
    localStorage.removeItem('atreus_server_url');
    writeFocusTimer(null); // its task is the other server's
    forgetLogbookDrafts();
    await forgetOffline();
    location.reload();
}

async function signIn(event) {
    event.preventDefault();
    const error = document.getElementById('sign-in-error');
    error.textContent = '';
    try {
        const response = await fetch(`${signInApi()}/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ password: document.getElementById('sign-in-password').value }),
        });
        const result = await response.json();
        if (!response.ok) {
            error.textContent = whyRefused(result);
            return;
        }
        if (SERVER_URL) localStorage.setItem(TOKEN_KEY, result.token);
        // Reloading would throw away what is typed in an open form
        const typing = [...document.querySelectorAll('.modal-overlay')].some(m => m.style.display === 'flex');
        if (!typing) return location.reload();
        hideSignIn();
        await fetchSettings();
        await syncAllData();
    } catch (err) {
        console.error("Sign-in failed:", err);
        error.textContent = 'The server did not answer';
    }
}

const FINISH_MS = 5000;

async function signOut() {
    const button = document.getElementById('btn-sign-out');
    button.disabled = true;
    if (!isOnDevice() && !await mayLeaveServer()) {
        button.disabled = false;
        return;
    }
    button.textContent = 'Signing out…';
    try {
        // What still waits for Undo is sent while there is a session to send it with
        commitPending();
        await Promise.race([committing, new Promise(done => setTimeout(done, FINISH_MS))]);
        await endSession();
    } finally {
        button.disabled = false;
        button.textContent = 'Sign out';
    }
}

async function endSession() {
    try {
        const response = await fetch(`${signInApi()}/auth/logout`, { method: 'POST', signal: AbortSignal.timeout(8000) });
        if (!response.ok) throw new Error(`logout: HTTP ${response.status}`);
    } catch (err) {
        console.error("Sign-out failed:", err);
        // A browser's cookie can only be removed by the server; the app can forget its token
        if (!sessionToken()) return alert('Not signed out: the server did not confirm it. Try again later.');
        if (!confirm('The server did not confirm the sign-out. Sign out on this device only? '
            + 'The server will keep the session open for up to 90 days.')) return;
    }
    localStorage.removeItem(TOKEN_KEY);
    shareWhileClosed();
    if (isOnDevice()) return location.reload(); // the tasks are this phone's
    writeFocusTimer(null); // it names a task
    forgetLogbookDrafts();
    storeShares([]);
    await forgetOffline();
    location.reload();
}

let signInKnown = false; // whether this server asks for a sign-in
let learning = null;

// Asked at the start, and again with each sync until the server says
function learnSignIn() {
    if (signInKnown || (isOnDevice() && !SYNC_URL)) return;
    learning ||= signInStatus().then(status => {
        if (!status) return;
        signInKnown = true;
        document.getElementById('btn-sign-out').hidden = !status.required;
        offerSignIn(status);
        if (status.required && !status.signed_in && !isOnDevice()) showSignIn();
    }).finally(() => { learning = null; });
}

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('sign-in-form').addEventListener('submit', signIn);
    document.getElementById('btn-sign-out').addEventListener('click', signOut);
    // Until the server says whether it asks for a sign-in, which it cannot while away
    document.getElementById('btn-sign-out').hidden = !sessionToken();
    const another = document.getElementById('btn-another-server');
    another.hidden = !SERVER_URL;
    if (isOnDevice()) another.textContent = 'Not now';
    another.addEventListener('click', useAnotherServer);
    appPlugin()?.addListener?.('appUrlOpen', ({ url }) => returnFromGoogle(url));
    // The link may be what started the app
    appPlugin()?.getLaunchUrl?.().then(launch => returnFromGoogle(launch?.url));
    learnSignIn();
});
