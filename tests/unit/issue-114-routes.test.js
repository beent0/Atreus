// The view in the URL hash, so Back and reload keep their place (#114).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const projects = [{ name: 'Inbox' }, { name: 'Areas/Health' }, { name: 'R&D #1' }];
// Results come from another context, so compare them as plain data.
const route = hash => JSON.parse(JSON.stringify(app.parseRoute(hash, projects)));

test('a view and a project each have a hash', () => {
    assert.strictEqual(app.routeHash({ view: 'today', project: null }), '#/today');
    assert.strictEqual(app.routeHash({ view: 'project', project: 'Areas/Health' }), '#/project/Areas%2FHealth');
});

test('a hash reads back as the route that wrote it', () => {
    for (const written of [
        { view: 'calendar', project: null },
        { view: 'project', project: 'Areas/Health' },
        { view: 'project', project: 'R&D #1' },
    ]) {
        assert.deepStrictEqual(route(app.routeHash(written)), written);
    }
});

test('anything unknown is the Inbox', () => {
    for (const hash of ['', '#', '#/nowhere', '#/project/Gone', '#/project/', '#/project/%E0%A4%A']) {
        assert.deepStrictEqual(route(hash), { view: 'inbox', project: null }, hash);
    }
});
