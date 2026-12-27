// The page, the service worker and the unit tests must name the same scripts (#69).
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const frontend = path.join(__dirname, '../../frontend');
const read = name => fs.readFileSync(path.join(frontend, name), 'utf8');
const inPage = [...read('index.html').matchAll(/<script src="([^"]+)"/g)].map(m => m[1]);
const cached = [...read('sw.js').matchAll(/'\.\/([^']+\.js\?v=\d+)'/g)].map(m => m[1]);

test('every script of the page is cached for offline use, at the same version', () => {
    assert.deepStrictEqual([...cached].sort(), [...inPage].sort());
});

test('every script in the folder is loaded by the page', () => {
    const files = fs.readdirSync(frontend, { recursive: true })
        .filter(name => name.endsWith('.js') && name !== 'sw.js').map(name => name.replaceAll('\\', '/'));
    assert.deepStrictEqual(inPage.map(src => src.split('?')[0]).sort(), files.sort());
});

test('no two scripts declare the same name, as they share one scope', () => {
    const seen = new Map();
    inPage.map(src => src.split('?')[0]).forEach(file => {
        for (const [, name] of read(file).matchAll(/^(?:async function|function|const|let|var|class) (\w+)/gm)) {
            assert.ok(!seen.has(name), `${name} is in ${seen.get(name)} and ${file}`);
            seen.set(name, file);
        }
    });
});
