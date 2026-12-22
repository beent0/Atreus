const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const DOWNLOADS = 'https://github.com/beent0/Atreus/releases/download/';

function release(tag, extra = {}) {
    return {
        tag_name: tag, draft: false, prerelease: tag.includes('testing'), published_at: '2026-12-22T00:13:25Z',
        assets: [{ browser_download_url: `${DOWNLOADS}${tag}/atreus-${tag}.apk` }], ...extra,
    };
}

test('versions are ordered as Android orders them', () => {
    assert.equal(app.versionCode('v1.1.0'), 1001000);
    assert.equal(app.versionCode('v1.2.0-testing.1'), 1001901); // as built by the release workflow
    assert.equal(app.versionCode('nightly'), null);
    const tags = app.appsIn(['v1.1.0', 'v1.2.0', 'v1.2.0-testing.2', 'v1.2.0-testing.10'].map(t => release(t))).map(a => a.tag);
    assert.deepEqual([...tags], ['v1.2.0', 'v1.2.0-testing.10', 'v1.2.0-testing.2', 'v1.1.0']);
});

test('only an app from our own releases is offered', () => {
    const apps = app.appsIn([
        release('v1.0.0', { assets: [] }), release('v1.0.1', { draft: true }), release('nightly'),
        release('v1.0.2', { assets: [{ browser_download_url: 'https://example.com/atreus.apk' }] }),
    ]);
    assert.equal(apps.length, 0);
});

test('a version says what it is', () => {
    const apps = app.appsIn(['v1.2.0-testing.1', 'v1.1.0', 'v1.0.4'].map(t => release(t)));
    assert.deepEqual([...apps.map(a => app.describeApp(a, apps, 1001901))], [
        'v1.2.0-testing.1 (22/12/26, testing, installed)', 'v1.1.0 (22/12/26, latest release)', 'v1.0.4 (22/12/26)']);
});

test('an older version comes with a warning', () => {
    const [newer, older] = app.appsIn([release('v1.2.0'), release('v1.0.0')]);
    assert.match(app.installAdvice(older, 1001000), /uninstall Atreus/);
    assert.match(app.installAdvice(newer, 1001000), /over this one/);
    assert.match(app.installAdvice(newer, 1, false), /uninstall Atreus/); // from build-apk.sh
    assert.doesNotMatch(app.installAdvice(older, null), /uninstall/);
});
