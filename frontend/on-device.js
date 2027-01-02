// The Android app keeps the tasks on the phone itself, where the server's own code answers inside
// the app (scripts/OnDevicePlugin.java, backend/on_device.py). The rest of the app takes the
// phone for one more server, at an address that leads nowhere. Sharing them: server-sync.js.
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

// ----------------- Leaving a server that had the tasks -----------------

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

// ----------------- Settings and Backups -----------------

// The fields that mean something only with a server, or only on the phone
function showHomeSettings() {
    for (const id of ['vault-path-setting', 'calendar-card']) document.getElementById(id).hidden = isOnDevice();
    if (!onDevicePlugin()) return;
    document.querySelector('label[for="setting-server-url"]').textContent = 'Your Atreus server (optional)';
    document.getElementById('setting-server-url-tip').hidden = true;
}

// The phone has no assistant of its own: with the address of an Ollama it has one, and with a
// server it asks the server's. Until the settings are read there is none to show.
const hasOllama = () => Boolean(state.settingsLoaded && state.settings.ollama_url);

function showAssistantButtons() {
    document.body.classList.toggle('no-assistant', isOnDevice() && !SYNC_URL && !hasOllama());
}

const assistantApi = () => isOnDevice() && SYNC_URL && !hasOllama() ? `${SYNC_URL}/api` : API_BASE;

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
    showAssistantButtons();
    document.getElementById('btn-open-backup').hidden = !isOnDevice();
    document.getElementById('btn-open-backup').onclick = openBackupFile;
    document.getElementById('backups-on-phone').hidden = !isOnDevice();
    document.querySelector('.app-install-card').hidden = Boolean(onDevicePlugin()); // it is installed
    setTimeout(() => {
        if (!appliedSync && !state.offline) document.getElementById('offline-bar').textContent = isOnDevice() ? 'Starting…' : 'Loading your tasks…';
    }, STARTING_MS);
});
