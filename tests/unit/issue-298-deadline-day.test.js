// A deadline Atreus cannot read still marks the due day on the calendar (#298).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

test("workload.js does not replace the calendar's deadline day", () => {
    const app = loadApp();
    for (const deadline of ['17h', 'Friday']) {
        assert.strictEqual(app.deadlineDay({ due_date: '2026-12-28', deadline }), '2026-12-28');
    }
});
