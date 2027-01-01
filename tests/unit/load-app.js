// Loads the frontend's plain browser scripts, in the order of index.html, into an isolated context.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const sources = ['offline.js', 'on-device.js', 'app.js', 'dates.js', 'share.js', 'unsent.js', 'quick-add.js', 'navigation.js', 'task-lists.js', 'calendar.js', 'filters.js', 'search.js', 'activity.js', 'matrix.js', 'changes.js', 'forms.js', 'settings.js', 'shortcuts.js', 'assistant.js', 'task-menu.js', 'js/year-layout.js', 'year.js', 'plan-year.js', 'logbook.js', 'review.js', 'datefields.js', 'focus-timer.js', 'workload.js', 'battery.js'].map(name =>
    fs.readFileSync(path.join(__dirname, '../../frontend', name), 'utf8'));

// `now` freezes the clock the script sees.
module.exports = function loadApp({ now = '2026-03-04T12:00:00Z' } = {}) {
    const frozen = new Date(now).getTime();
    class FrozenDate extends Date {
        constructor(...args) {
            super(...(args.length ? args : [frozen]));
        }
        static now() { return frozen; }
    }
    const context = vm.createContext({
        Date: FrozenDate,
        crypto: globalThis.crypto,
        localStorage: { getItem: () => null },
        document: { addEventListener() {} },
        window: { addEventListener() {} },
        console,
    });
    sources.forEach(source => vm.runInContext(source, context));
    return context;
};
