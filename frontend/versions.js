// ================= APP VERSIONS =================
// Lists the released Android apps and downloads the chosen one. GitHub is asked only when the
// button is pressed; nothing is sent with the question.
const RELEASES_URL = 'https://api.github.com/repos/beent0/Atreus/releases?per_page=50';
const DOWNLOADS = 'https://github.com/beent0/Atreus/releases/download/';

let installedApp = null; // { build, released }, or null in a browser
let releasedApps = [];

// The number Android orders versions by. The same sum as scripts/release_version.py.
function versionCode(tag) {
    const [, major, minor, patch, testing] = tag.match(/^v(\d+)\.(\d+)\.(\d+)(?:-testing\.(\d+))?$/) || [];
    if (major === undefined) return null;
    return major * 1000000 + minor * 1000 + Number(patch) + (testing ? Number(testing) - 100 : 0);
}

// Newest first, leaving out releases without an app of ours to download.
function appsIn(releases) {
    return releases.flatMap(release => {
        const url = release.assets.map(asset => asset.browser_download_url)
            .find(url => url.startsWith(DOWNLOADS) && url.endsWith('.apk'));
        const code = versionCode(release.tag_name);
        if (release.draft || !url || code === null) return [];
        return [{ tag: release.tag_name, code, url, testing: release.prerelease, day: release.published_at.slice(0, 10) }];
    }).sort((a, b) => b.code - a.code);
}

function describeApp(app, apps, build) {
    const words = [formatDateDMY(app.day)];
    if (app.testing) words.push('testing');
    if (app === apps.find(a => !a.testing)) words.push('latest release');
    if (app.code === build) words.push('installed');
    return `${app.tag} (${words.join(', ')})`;
}

// What Android will make of installing `app`.
function installAdvice(app, build, signedByUs = true) {
    if (!build) return 'An app for Android. Open the downloaded file on the phone to install it.';
    if (!signedByUs) {
        return 'The app you have was built by hand, and Android will not install a released one over it. Download it, '
            + 'uninstall Atreus, open the file, then enter the server address again. Your tasks are on the server and stay.';
    }
    if (app.code === build) return 'This is the version you have.';
    if (app.code > build) return 'Open the downloaded file to install it over this one. Your settings stay.';
    return 'Older than the one you have, and Android will not install it over a newer one. Download it, '
        + 'uninstall Atreus, open the file, then enter the server address again. Your tasks are on the server and stay.';
}

async function showVersions() {
    const button = document.getElementById('versions-check');
    const status = document.getElementById('versions-status');
    button.disabled = true;
    status.textContent = 'Asking GitHub…';
    try {
        const res = await fetch(RELEASES_URL, { signal: AbortSignal.timeout(10000) });
        if (!res.ok) throw new Error(`releases: HTTP ${res.status}`);
        releasedApps = appsIn(await res.json());
        status.textContent = releasedApps.length ? '' : 'There is no released app yet.';
    } catch (err) {
        console.error("Error listing the versions:", err);
        status.textContent = 'Could not get the versions from GitHub. Check the internet connection and try again.';
    }
    button.disabled = false;
    if (!releasedApps.length) return;
    const select = document.getElementById('versions-select');
    select.innerHTML = '';
    releasedApps.forEach(app => select.add(new Option(describeApp(app, releasedApps, installedApp?.build), app.tag)));
    document.getElementById('versions-choice').hidden = false;
    chooseVersion();
}

function chooseVersion() {
    const app = releasedApps.find(a => a.tag === document.getElementById('versions-select').value);
    const link = document.getElementById('versions-download');
    link.href = app.url;
    link.lastChild.textContent = ` Download ${app.tag}`;
    document.getElementById('versions-advice').textContent = installAdvice(app, installedApp?.build, installedApp?.released);
}

async function setupVersions() {
    document.getElementById('versions-check').onclick = showVersions;
    document.getElementById('versions-select').onchange = chooseVersion;
    // Only the Android app has this; in a browser the server decides the version.
    const info = await window.Capacitor?.Plugins?.App?.getInfo?.().catch(() => null);
    if (!info) return;
    // The release workflow names a version after its tag; one from build-apk.sh is signed with another key.
    installedApp = { build: Number(info.build), released: versionCode(info.version) !== null };
    document.getElementById('versions-installed').textContent = `You have ${info.version}.`;
}
