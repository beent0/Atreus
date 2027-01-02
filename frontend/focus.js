// ================= FOCUS =================
// Where the keyboard is. Lists are rebuilt at every change and sync, so a focused control is
// remembered by what it stands for and found again. Dialogs take the focus, hold it while the
// page behind is inert, and give it back.

// The parts of a list that keep their name when it is rebuilt.
const KEYED = '[data-task-id], [data-project], [data-item], [data-date]';

function focusKey(control) {
    const item = control.closest(KEYED);
    if (!item) return null;
    const { taskId, project, item: yearItem, date } = item.dataset;
    // A task that was ticked or reopened goes to another group, where the focus does not follow.
    return `${taskId ?? project ?? yearItem ?? date} ${item.classList.contains('completed')}`;
}

// Which of an item's buttons it is. Those of no item are told apart by their titles.
function focusKind(control) {
    return `${control.classList[0]} ${control.closest(KEYED) ? control.dataset.action : control.title}`;
}

function controlsLike(place) {
    return [...place.list.querySelectorAll('button')].filter(b => focusKind(b) === place.kind && canFocus(b));
}

const canFocus = control => control.isConnected && !control.closest('[inert]')
    && control.checkVisibility({ visibilityProperty: true });

// Null when nothing has the focus.
function placeOf(control) {
    if (!control || control === document.body) return null;
    const place = {
        control,
        list: control.closest('.view-content, #sidebar-projects-list'),
        key: focusKey(control),
        kind: focusKind(control),
        byKeyboard: control.matches(':focus-visible'),
    };
    place.index = place.list ? controlsLike(place).indexOf(control) : -1;
    return place;
}

function controlAt(place) {
    const same = place.control.id ? document.getElementById(place.control.id) : place.control;
    if (same && canFocus(same)) return same;
    if (place.list) {
        const controls = controlsLike(place);
        // A task can be listed twice: the nearest is the one that had the focus.
        const found = controls.map((control, i) => ({ control, away: Math.abs(i - place.index) }))
            .filter(({ control }) => focusKey(control) === place.key && (place.key || controls[place.index] === control))
            .sort((a, b) => a.away - b.away)[0];
        if (found) return found.control;
        // Its item is gone, so the next one, now in its place. Not after a press of the mouse:
        // Space would then act on a row that nobody chose.
        if (!place.byKeyboard) return null;
        if (controls.length) return controls[Math.min(Math.max(place.index, 0), controls.length - 1)];
    }
    if (!place.byKeyboard) return null;
    const title = document.getElementById('current-view-title');
    title.tabIndex = -1;
    return title;
}

function focusPlace(place) {
    controlAt(place)?.focus({ preventScroll: true });
}

// Redraws a view without taking the focus from it.
function keepFocus(draw) {
    const control = document.activeElement;
    const place = control?.closest('.view-content') ? placeOf(control) : null;
    draw();
    if (place && !control.isConnected && document.activeElement === document.body) focusPlace(place);
}

// ----------------- Dialogs -----------------
let openDialogs = []; // {id, modal, opener}, the top one last

// Focuses the dialog's close button, which raises no keyboard on a phone. A form that starts in
// a field focuses it after this. One that opens after a wait can say who opened it.
function showDialog(id, { modal = true, opener = placeOf(document.activeElement) } = {}) {
    const dialog = document.getElementById(id);
    dialog.style.display = 'flex';
    if (openDialogs.some(d => d.id === id)) return;
    openDialogs.push({ id, modal, opener });
    coverPage();
    dialog.querySelector('.btn-modal-close')?.focus({ preventScroll: true });
}

// For a dialog that is modal on some screens only, when the window changes under it.
function setModal(id, modal) {
    const open = openDialogs.find(d => d.id === id);
    if (!open) return;
    open.modal = modal;
    coverPage();
}

// It fades out for a moment longer, so the focus must leave it now.
function hideDialog(id) {
    const dialog = document.getElementById(id);
    if (dialog.contains(document.activeElement)) document.activeElement.blur();
    dialog.style.display = 'none';
    const closed = openDialogs.find(d => d.id === id);
    if (!closed) return;
    openDialogs = openDialogs.filter(d => d !== closed);
    coverPage();
    // A share or a pressed notification may have waited (share.js, reminders.js)
    if (!openDialogs.length) setTimeout(() => { openShare(); window.openPressedReminder?.(); });
    // Someone who has gone on to something else keeps the focus there.
    if (closed.opener && document.activeElement === document.body) focusPlace(closed.opener);
}

// What is under a dialog or the open drawer takes no focus. The toast still speaks, but its
// button is covered.
function coverPage() {
    if (!document.getElementById('sign-in').hidden) return; // it covers everything by itself
    const modal = openDialogs.some(d => d.modal);
    const drawer = document.getElementById('app-sidebar').classList.contains('active');
    document.querySelector('.app-container').inert = modal;
    document.querySelector('.main-panel').inert = drawer;
    for (const id of ['fab-add', 'ai-chat-toggle']) document.getElementById(id).inert = modal || drawer;
    // The assistant covers a phone's screen, but not itself nor the toast
    const over = openDialogs.some(d => d.modal && d.id !== 'ai-chat-panel');
    for (const id of ['ai-chat-panel', 'undo-toast-btn']) document.getElementById(id).inert = over || drawer;
}

// A held Enter presses once: the focus has moved on, and the next press would act on something else.
document.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' || !e.repeat || !e.target.closest?.('button, [role="button"]')) return;
    e.preventDefault();
    e.stopPropagation();
}, true);
