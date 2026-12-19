// Loads frontend/app.js, a plain browser script, into an isolated context.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../../frontend/app.js'), 'utf8');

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
        localStorage: { getItem: () => null },
        document: { addEventListener() {} },
        window: { addEventListener() {} },
        console,
    });
    vm.runInContext(source, context);
    return context;
};
