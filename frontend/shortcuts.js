// Keyboard shortcuts.
// Shares the globals of app.js and the other scripts.

// ================= KEYBOARD SHORTCUTS =================
// `g` then a letter goes to a view. The navigation buttons name their keys in index.html.
const GO_KEYS = {
    i: 'inbox', t: 'today', u: 'upcoming', c: 'calendar', y: 'year', m: 'matrix', w: 'workload', r: 'review',
    f: 'filters', a: 'analytics', b: 'backups', s: 'settings',
};
const GO_WAIT_MS = 1500;
let goPressedAt = 0;

async function handleShortcut(e) {
    // Not while typing, and never over the browser's own keys.
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat
            || e.target.closest('input, textarea, select, [contenteditable]')) return;
    // Undo also answers over a menu or a matrix box, but not from under a dialog.
    if (e.key === 'z') {
        const undo = document.getElementById('undo-toast-btn');
        if (!undo.hidden && !undo.closest('[inert]')) undo.click();
        return;
    }
    if (overlays.length) return;
    const going = Date.now() - goPressedAt < GO_WAIT_MS;
    goPressedAt = 0;
    if (going && GO_KEYS[e.key]) {
        switchView(GO_KEYS[e.key]);
    } else if (e.key === 'g') {
        goPressedAt = Date.now();
    } else if (e.key === 'n') {
        e.preventDefault(); // or the letter lands in the title
        openAddTaskModal();
    } else if (e.key === 's') {
        e.preventDefault(); // or the letter lands in the search
        openSearch();
    } else if (e.key === '/') {
        e.preventDefault();
        await switchView('filters');
        document.getElementById('filter-query-input').focus();
    }
}
