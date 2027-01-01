// Atreus without a server: in the Android app the tasks can be kept on the phone itself, where
// the server's own code answers inside the app (scripts/OnDevicePlugin.java, backend/on_device.py).
// The rest of the app takes the phone for one more server, at an address that leads nowhere.
const ON_DEVICE = 'http://this-phone.invalid';
const STARTING_MS = 800; // a start quicker than this is not spoken of

function onDevicePlugin() {
    return window.Capacitor?.Plugins?.OnDevice;
}

function isOnDevice() {
    return SERVER_URL === ON_DEVICE;
}

// What `fetch` does for a server. A time limit is not kept: nothing can be lost on the
// way, and a change given up on would still be made.
async function deviceFetch(input, options = {}) {
    const plugin = onDevicePlugin();
    if (!plugin) throw new TypeError('The tasks are kept on a phone, and this is not its app');
    const { status, body } = await plugin.request({
        method: options.method || 'GET',
        path: String(input).slice(ON_DEVICE.length),
        body: options.body ?? null,
    });
    return new Response(body, { status, headers: { 'Content-Type': 'application/json' } });
}

// ----------------- Choosing where the tasks are kept -----------------

// Everything this device knows of the place that is left, but not what is kept there.
async function moveTo(address) {
    const toPhone = address === ON_DEVICE;
    if (!await mayLeaveServer(toPhone)) return false;
    localStorage.removeItem(TOKEN_KEY); // they belong to the server being left
    localStorage.removeItem(VERIFIER_KEY);
    localStorage.setItem('atreus_server_url', address);
    writeFocusTimer(null); // its task is the old server's
    forgetLogbookDrafts();
    storeShares([]);
    await forgetOffline(toPhone ? takenAlong(await readWaiting()) : []);
    return true;
}

// Asked once, by an app that has neither
function offerHome() {
    const screen = document.getElementById('choose-home');
    if (!onDevicePlugin() || SERVER_URL) return;
    screen.hidden = false;
    for (const other of document.body.children) {
        if (other !== screen) other.inert = true;
    }
    document.getElementById('btn-home-phone').focus();
}

// What was shared before the choice waits for the add form, as nothing is left here.
function settleIn(address) {
    localStorage.setItem('atreus_server_url', address);
    location.reload();
}

async function settleOnServer(event) {
    event.preventDefault();
    const error = document.getElementById('home-error');
    const button = document.getElementById('btn-home-server');
    const address = normalizeServerUrl(document.getElementById('home-address').value);
    error.textContent = address ? '' : 'Type the address of your server.';
    if (!address) return;
    if (button.getAttribute('aria-busy') === 'true') return;
    button.setAttribute('aria-busy', 'true'); // not disabled, which would lose the focus
    button.textContent = 'Checking…';
    const reached = await reachesServer(address);
    button.removeAttribute('aria-busy');
    button.textContent = 'Use this server';
    if (reached) settleIn(address);
    else error.textContent = 'Atreus did not answer there. Check the address and the network.';
}

// ----------------- Settings and Backups -----------------

// The fields that mean something only with a server, or only on the phone
function showHomeSettings() {
    const home = document.getElementById('setting-home');
    const phone = home.value === 'phone';
    document.getElementById('home-setting').hidden = !onDevicePlugin();
    document.getElementById('server-url-setting').hidden = phone;
    for (const id of ['vault-path-setting', 'calendar-card']) document.getElementById(id).hidden = isOnDevice();
    document.getElementById('setting-home-tip').textContent = phone
        ? 'No server and no network needed. The tasks are on this phone only, and uninstalling Atreus deletes them: save a copy from Backups.'
        : 'This phone and your other devices share the tasks on your server.';
}

// The phone has no assistant of its own. With the address of an Ollama it has one; until the
// settings are read there is none to show.
function showAssistantButtons() {
    document.body.classList.toggle('no-assistant', isOnDevice() && !(state.settingsLoaded && state.settings.ollama_url));
}

async function saveBackupCopy(filename) {
    try {
        const { saved } = await onDevicePlugin().saveBackup({ filename });
        if (saved) showToast('Copy saved');
    } catch (err) {
        console.error('Saving a copy failed:', err);
        alert(`The copy was not saved: ${err.message}`);
    }
}

// The file joins the list, and restoring it is asked about as for any other
async function openBackupFile() {
    try {
        const { filename } = await onDevicePlugin().openBackup();
        if (!filename) return;
        await fetchBackups();
        await triggerRestoreBackup(filename);
    } catch (err) {
        console.error('Opening a backup failed:', err);
        alert(`The file was not opened: ${err.message}`);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    offerHome();
    showAssistantButtons();
    document.getElementById('btn-home-phone').onclick = () => settleIn(ON_DEVICE);
    document.getElementById('home-form').onsubmit = settleOnServer;
    document.getElementById('setting-home').onchange = showHomeSettings;
    document.getElementById('btn-open-backup').hidden = !isOnDevice();
    document.getElementById('btn-open-backup').onclick = openBackupFile;
    document.getElementById('backups-on-phone').hidden = !isOnDevice();
    if (!isOnDevice()) return;
    setTimeout(() => {
        if (!appliedSync && !state.offline) document.getElementById('offline-bar').textContent = 'Starting…';
    }, STARTING_MS);
});
