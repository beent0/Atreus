// ================= APP VERSION =================
// Only the Android app knows its own version; in a browser the server decides it.
async function setupVersions() {
    const info = await window.Capacitor?.Plugins?.App?.getInfo?.().catch(() => null);
    if (info) document.getElementById('versions-installed').textContent = `You have ${info.version}.`;
}
