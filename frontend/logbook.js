// ================= THE LOGBOOK =================
// What happened each day. Today ends in one quiet line that opens the sheet of a day.
// Loaded after app.js and year.js, whose state, dates, overlays, forms and `make` it uses.
const LOGBOOK_FROM = 18;  // the hour Today starts to ask
const LOGBOOK_UNTIL = 4;  // before this hour it asks about the day before
const DRAFTS_KEY = 'atreus_logbook_drafts';

// ----------------- Without the page -----------------
// The day Today asks about, or null while it does not ask.
function askingDay(now, { open, done }) {
    if (now.getHours() < LOGBOOK_UNTIL) return shiftDay(toLocalISO(now), -1);
    return now.getHours() >= LOGBOOK_FROM || (!open && done) ? toLocalISO(now) : null;
}

function shiftDay(iso, days) {
    const [year, month, day] = iso.split('-').map(Number);
    return toLocalISO(new Date(year, month - 1, day + days));
}

// The lesson is one optional last line, `Lesson:: text`. `gap` is what stands before it.
const LESSON_GAP = '\n\n';

function splitEntry(entry) {
    const match = entry.match(/(^|\n)Lesson::[ \t]*(\S[^\n]*)\s*$/);
    if (!match) return { text: entry, lesson: '', gap: LESSON_GAP };
    const text = entry.slice(0, match.index).trimEnd();
    const gap = text ? entry.slice(text.length, match.index + match[1].length) : LESSON_GAP;
    return { text, lesson: match[2].trimEnd(), gap };
}

function joinEntry(text, lesson, gap = LESSON_GAP) {
    const body = text.replace(/^(?:[^\S\n]*\n)+/, '').trimEnd();
    return [body, lesson.trim() && `Lesson:: ${lesson.trim()}`].filter(Boolean).join(gap);
}

// Short enough for one line beside the arrows on a phone.
function logbookDate(day, today) {
    const [year, month, date] = day.split('-').map(Number);
    const weekday = new Date(year, month - 1, date).toLocaleDateString('en-US', { weekday: 'short' });
    return `${weekday} ${date} ${MONTHS_SHORT[month - 1]}${day.slice(0, 4) === today.slice(0, 4) ? '' : ` ${year}`}`;
}

function firstLine(entry) {
    const { text, lesson } = splitEntry(entry);
    return text.split('\n').map(line => line.trim()).find(Boolean) || lesson;
}

// ----------------- What is typed but not saved, by day: {entry, was} -----------------
// Every window of the app on this device shares them.
function logbookDrafts() {
    try {
        return JSON.parse(localStorage.getItem(DRAFTS_KEY)) || {};
    } catch {
        return {};
    }
}

function keepDraft(day, draft) {
    const drafts = logbookDrafts();
    if (draft) drafts[day] = draft;
    else delete drafts[day];
    try {
        localStorage.setItem(DRAFTS_KEY, JSON.stringify(drafts));
    } catch (err) {
        console.error("Could not keep the draft:", err); // storage is full: closing the sheet asks
    }
}

const sameDraft = (a, b) => a?.entry === b?.entry && a?.was === b?.was;

// Asked before leaving the server, which drops the drafts. False keeps the user where they are.
const LOGBOOK_WARNING = 'Your logbook has an unsent entry, which will be lost.';

function logbookUnsent() {
    const unkept = logbookDay && !keepTyped(); // the open sheet's, which no draft could hold
    return Boolean(unkept || Object.values(logbookDrafts()).some(draft => draft.entry));
}

function mayForgetLogbookDrafts() {
    return !logbookUnsent() || confirm(`${LOGBOOK_WARNING} Continue?`);
}

// On leaving the server, so that nothing typed is saved to another one.
function forgetLogbookDrafts() {
    logbookWas = null; // or a sheet still open keeps its text again as the page reloads
    localStorage.removeItem(DRAFTS_KEY);
}

// The server's {day, text, done}, or {error} with why there is none. Without `done` it is quick
// to answer, however many tasks there are. `unsupported` is a server that has no logbook.
async function readLogbookDay(day, { done = true } = {}) {
    try {
        const res = await fetch(`${API_BASE}/logbook/${day}${done ? '' : '?done=false'}`,
            { signal: AbortSignal.timeout(8000) });
        if (res.status === 404) return { unsupported: true, error: 'This server has no logbook' };
        const page = await res.json();
        if (!res.ok) throw new Error(page.detail);
        return page;
    } catch (err) {
        console.error("Error reading the logbook:", err);
        return { error: err.message.startsWith('Logbook/') ? err.message : 'Could not read this day from the server' };
    }
}

// ----------------- The line under Today's tasks -----------------
let logbookLine = null;  // the entry the line is about: {day, text}
let logbookAsked = 0;    // answers to anything but the last question are dropped

function onTodayView() {
    return !state.activeProject && state.activeView === 'today';
}

function logbookAsks() {
    return askingDay(new Date(),
        todayProgress(state.tasks, (state.stats?.completed_today || 0) + completing.size, getTodayISO()));
}

function showLogbookLine() {
    const asked = logbookAsks();
    const line = document.getElementById('logbook-line');
    line.hidden = !onTodayView() || logbookLine?.day !== (asked || getTodayISO());
    if (line.hidden) return;
    const draftDay = unsavedDay(logbookLine.day);
    const written = firstLine(logbookLine.text);
    line.classList.toggle('asking', Boolean(asked) && !written && !draftDay);
    document.getElementById('logbook-line-text').textContent = draftDay
        ? `Not saved yet (${logbookDate(draftDay, getTodayISO())}): ${firstLine(logbookDrafts()[draftDay].entry) || 'an emptied entry'}`
        : written || (asked ? 'What happened?' : 'Logbook');
}

// The day with a draft that the line is about: its own, or else the latest one.
function unsavedDay(day) {
    const days = Object.keys(logbookDrafts()).filter(d => d <= getTodayISO()).sort();
    return days.includes(day) ? day : days.at(-1);
}

async function drawLogbook() {
    showLogbookLine();
    if (!onTodayView()) return;
    const asked = ++logbookAsked;
    const page = await readLogbookDay(logbookAsks() || getTodayISO(), { done: false });
    if (asked !== logbookAsked) return;
    if (page.day) logbookLine = page;
    else if (page.unsupported) logbookLine = null;
    showLogbookLine();
}

// ----------------- The sheet of a day -----------------
let logbookDay = null;  // the day on the sheet
let logbookWas = null;  // its text as the form was filled from; null while it is not known
let logbookGap = LESSON_GAP; // what stands before its lesson
let logbookKept = null; // the draft as this sheet last read or kept it
let logbookTurn = 0;    // numbers each opening of a day

const logbookField = name => document.getElementById(`logbook-input-${name}`);
const typedEntry = () => joinEntry(logbookField('text').value, logbookField('lesson').value, logbookGap);

function entryChanged() {
    const { text, lesson, gap } = splitEntry(logbookWas);
    return typedEntry() !== joinEntry(text, lesson, gap);
}

function fillLogbookForm(entry) {
    const { text, lesson, gap } = splitEntry(entry);
    logbookGap = gap;
    logbookField('text').value = text;
    logbookField('lesson').value = lesson;
}

function showLogbookState() {
    const ready = logbookWas !== null;
    const changed = ready && entryChanged();
    logbookField('text').disabled = !ready;
    logbookField('lesson').disabled = !ready;
    document.querySelector('#logbook-form [type="submit"]').disabled = !changed;
    const discard = document.getElementById('logbook-discard');
    discard.hidden = !changed;
    discard.disabled = isSaving('logbook');
}

// Keeps what is typed as the day's draft, unless another window has left its own there since.
// True if nothing would be lost by leaving the day.
function keepTyped() {
    if (logbookWas === null) return true;
    const typed = entryChanged() ? { entry: typedEntry(), was: logbookWas } : null;
    const stored = logbookDrafts()[logbookDay] || null;
    if (!stored || sameDraft(stored, logbookKept)) {
        if (typed || stored) keepDraft(logbookDay, typed);
        logbookKept = logbookDrafts()[logbookDay] || null;
    }
    return !typed || sameDraft(typed, logbookDrafts()[logbookDay]);
}

const mayLeaveDay = () => keepTyped() || confirm('Discard your unsaved changes?');

function turnLogbook(by) {
    if (!isSaving('logbook') && mayLeaveDay()) openLogbookDay(shiftDay(logbookDay, by));
}

// Opens the sheet on a day, or turns it to another one.
async function openLogbookDay(day) {
    if (day > getTodayISO() || isSaving('logbook')) return;
    const turn = ++logbookTurn;
    logbookDay = day;
    logbookWas = null;
    logbookKept = null;
    newForm('logbook');
    showFormError('logbook-form-error', '');
    fillLogbookForm('');
    showLogbookState();
    showFinished([]);
    document.getElementById('logbook-date').textContent = logbookDate(day, getTodayISO());
    const next = document.getElementById('logbook-next');
    const wasOnNext = document.activeElement === next;
    next.disabled = day >= getTodayISO();
    if (wasOnNext && next.disabled) document.getElementById('logbook-prev').focus();
    showDialog('logbook-modal');
    openOverlay('logbook', dismissLogbook);

    const page = await readLogbookDay(day);
    if (turn !== logbookTurn || logbookDay !== day) return;
    const draft = logbookDrafts()[day];
    if (!page.day) showFormError('logbook-form-error', page.error);
    if (!page.day && !draft) return;
    // A draft is saved over the text it was begun from, so a change since is noticed
    logbookWas = draft ? draft.was : page.text;
    fillLogbookForm(draft ? draft.entry : page.text);
    logbookKept = draft || null;
    if (draft && page.text === draft.entry) { // it was saved after all
        logbookWas = page.text;
        keepTyped();
    }
    showFinished(page.done || []);
    showLogbookState();
    if (!isPhone() && !document.activeElement.closest('#logbook-prev, #logbook-next')) logbookField('text').focus();
}

// What was finished that day is looked up, not written into the entry.
function showFinished(done) {
    const waiting = logbookDay === getTodayISO() ? [...completing].map(entry => entry.task) : [];
    const tasks = [...done, ...waiting.filter(task => !done.some(t => plainId(t.id) === plainId(task.id)))];
    document.getElementById('logbook-done').hidden = !tasks.length;
    document.getElementById('logbook-done-count').textContent = `Done: ${countOf(tasks.length, 'task')}`;
    document.getElementById('logbook-done-list').replaceChildren(...tasks.map(task => make('li', '', task.title)));
}

function typedInLogbook() {
    keepTyped();
    showLogbookState();
}

function discardLogbookDraft() {
    if (isSaving('logbook') || !confirm('Discard your unsaved changes?')) return;
    if (sameDraft(logbookDrafts()[logbookDay], logbookKept)) keepDraft(logbookDay, null);
    openLogbookDay(logbookDay);
}

async function saveLogbook(e) {
    e.preventDefault();
    if (isSaving('logbook') || logbookWas === null || !entryChanged()) return;
    const day = logbookDay;
    const text = typedEntry();
    if (!text && !confirm('Remove this day from the logbook?')) return;
    const stillOpen = startSaving('logbook');
    const fields = ['text', 'lesson'].map(logbookField);
    fields.forEach(field => { field.readOnly = true; });
    document.getElementById('logbook-discard').disabled = true;
    const send = was => sendChange(`/logbook/${day}`, { text, was }, 'PUT');
    let result = await send(logbookWas);
    if (result.error) {
        const now = await readLogbookDay(day);
        if (now.day && now.text === text) {
            result = now; // it was saved, and only the answer was lost
        } else if (now.day && now.text !== logbookWas
                && confirm('This entry was changed somewhere else since you opened it. Save over those changes?')) {
            result = await send(now.text);
        }
    }
    fields.forEach(field => { field.readOnly = false; });
    stillOpen();
    if (result.error) {
        keepTyped();
        showLogbookState();
        showFormError('logbook-form-error', `Could not save: ${result.error}`);
        return;
    }
    // One that another window left there is not what was saved
    const stored = logbookDrafts()[day];
    if (stored && (sameDraft(stored, logbookKept) || stored.entry === text)) keepDraft(day, null);
    if (logbookLine?.day === day) logbookLine = { ...logbookLine, text: result.text };
    closeLogbook();
}

function closeLogbook() {
    logbookTurn++;
    logbookDay = null;
    hideDialog('logbook-modal');
    closeOverlay('logbook');
    drawLogbook();
    if (state.activeView === 'year') refreshYear(); // its mark may be new or gone
    else document.getElementById('logbook-line').focus();
}

// Asks only when what is typed could not be kept as a draft.
function dismissLogbook() {
    dismiss('logbook', () => !keepTyped(), closeLogbook);
}

function setupLogbook() {
    const on = (id, handler) => { document.getElementById(id).onclick = handler; };
    on('logbook-line', () => openLogbookDay(unsavedDay(logbookLine.day) || logbookLine.day));
    on('logbook-prev', () => turnLogbook(-1));
    on('logbook-next', () => turnLogbook(1));
    on('btn-logbook-close', dismissLogbook);
    on('logbook-discard', discardLogbookDraft);
    const form = document.getElementById('logbook-form');
    form.onsubmit = saveLogbook;
    form.oninput = typedInLogbook;
    // The page itself is closing: the browser asks, in its own words
    window.addEventListener('beforeunload', (e) => {
        if (logbookDay && !keepTyped()) e.preventDefault();
    });
    form.onkeydown = (e) => {
        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) form.requestSubmit();
    };
}
