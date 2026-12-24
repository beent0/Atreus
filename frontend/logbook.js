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

// The lesson is one optional last line, `Lesson:: text`.
function splitEntry(entry) {
    const match = entry.match(/(?:^|\n)Lesson::[ \t]*(\S[^\n]*)\s*$/);
    if (!match) return { text: entry, lesson: '' };
    return { text: entry.slice(0, match.index).trimEnd(), lesson: match[1].trimEnd() };
}

function joinEntry(text, lesson) {
    const body = text.replace(/^(?:[^\S\n]*\n)+/, '').trimEnd();
    return [body, lesson.trim() && `Lesson:: ${lesson.trim()}`].filter(Boolean).join('\n\n');
}

function firstLine(entry) {
    const { text, lesson } = splitEntry(entry);
    return text.split('\n').map(line => line.trim()).find(Boolean) || lesson;
}

// ----------------- What is typed but not saved, by day: {entry, was} -----------------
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
        console.error("Could not keep the draft:", err); // storage is full: it is still in the form
    }
}

// The server's {day, text, done}, 'unsupported' from one without a logbook, or null.
async function readLogbookDay(day) {
    try {
        const res = await fetch(`${API_BASE}/logbook/${day}`, { signal: AbortSignal.timeout(8000) });
        if (res.status === 404) return 'unsupported';
        if (!res.ok) throw new Error(`logbook: HTTP ${res.status}`);
        return await res.json();
    } catch (err) {
        console.error("Error reading the logbook:", err);
        return null;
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
    const day = logbookAsks();
    const line = document.getElementById('logbook-line');
    line.hidden = !onTodayView() || logbookLine?.day !== (day || getTodayISO());
    if (line.hidden) return;
    const draft = logbookDrafts()[logbookLine.day];
    const written = firstLine(logbookLine.text);
    line.classList.toggle('asking', Boolean(day) && !written && !draft);
    document.getElementById('logbook-line-text').textContent = draft
        ? `Not saved yet: ${firstLine(draft.entry) || 'an emptied entry'}`
        : written || (day ? 'What happened?' : 'Logbook');
}

async function drawLogbook() {
    showLogbookLine();
    if (!onTodayView()) return;
    const asked = ++logbookAsked;
    const page = await readLogbookDay(logbookAsks() || getTodayISO());
    if (asked !== logbookAsked) return;
    if (page) logbookLine = page === 'unsupported' ? null : page;
    showLogbookLine();
}

// ----------------- The sheet of a day -----------------
let logbookDay = null;  // the day on the sheet
let logbookWas = null;  // its text as the form was filled from; null while it is not known
let logbookTurn = 0;    // numbers each opening of a day

const logbookField = name => document.getElementById(`logbook-input-${name}`);
const typedEntry = () => joinEntry(logbookField('text').value, logbookField('lesson').value);

function entryChanged() {
    const { text, lesson } = splitEntry(logbookWas);
    return typedEntry() !== joinEntry(text, lesson);
}

function fillLogbookForm(entry) {
    const { text, lesson } = splitEntry(entry);
    logbookField('text').value = text;
    logbookField('lesson').value = lesson;
}

function showLogbookState() {
    const ready = logbookWas !== null;
    const changed = ready && entryChanged();
    logbookField('text').disabled = !ready;
    logbookField('lesson').disabled = !ready;
    document.querySelector('#logbook-form [type="submit"]').disabled = !changed;
    document.getElementById('logbook-discard').hidden = !changed;
}

// Opens the sheet on a day, or turns it to another one.
async function openLogbookDay(day) {
    if (day > getTodayISO() || isSaving('logbook')) return;
    const turn = ++logbookTurn;
    logbookDay = day;
    logbookWas = null;
    newForm('logbook');
    showFormError('logbook-form-error', '');
    fillLogbookForm('');
    showLogbookState();
    showFinished([]);
    document.getElementById('logbook-date').textContent = `${formatDateLong(day)} ${day.slice(0, 4)}`;
    document.getElementById('logbook-next').disabled = day >= getTodayISO();
    document.getElementById('logbook-modal').style.display = 'flex';
    openOverlay('logbook', dismissLogbook);

    const page = await readLogbookDay(day);
    if (turn !== logbookTurn || logbookDay !== day) return;
    const draft = logbookDrafts()[day];
    if (!page?.day && !draft) {
        showFormError('logbook-form-error', 'Could not read this day from the server');
        return;
    }
    // A draft is saved over the text it was begun from, so a change since is noticed
    logbookWas = draft ? draft.was : page.text;
    fillLogbookForm(draft ? draft.entry : page.text);
    if (draft && page?.text === draft.entry) {
        logbookWas = page.text;
        keepDraft(day, null);
    }
    showFinished(page?.done || []);
    showLogbookState();
    if (!isPhone() && !document.activeElement.closest('.logbook-days')) logbookField('text').focus();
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
    if (logbookWas === null) return;
    keepDraft(logbookDay, entryChanged() ? { entry: typedEntry(), was: logbookWas } : null);
    showLogbookState();
}

function discardLogbookDraft() {
    if (!confirm('Discard your unsaved changes?')) return;
    keepDraft(logbookDay, null);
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
    const send = was => sendChange(`/logbook/${day}`, { text, was }, 'PUT');
    let result = await send(logbookWas);
    if (result.error) {
        const now = await readLogbookDay(day);
        if (now?.day && now.text === text) {
            result = now; // it was saved, and only the answer was lost
        } else if (now?.day && now.text !== logbookWas
                && confirm('This entry was changed somewhere else since you opened it. Save over those changes?')) {
            result = await send(now.text);
        }
    }
    fields.forEach(field => { field.readOnly = false; });
    stillOpen();
    if (result.error) {
        showLogbookState();
        showFormError('logbook-form-error', `Could not save: ${result.error}`);
        return;
    }
    keepDraft(day, null);
    if (logbookLine?.day === day) logbookLine = { ...logbookLine, text: result.text };
    closeLogbook();
}

function closeLogbook() {
    logbookTurn++;
    logbookDay = null;
    hideDialog('logbook-modal');
    closeOverlay('logbook');
    drawLogbook();
}

// Nothing is asked: what is typed is kept as a draft.
function dismissLogbook() {
    dismiss('logbook', () => false, closeLogbook);
}

function setupLogbook() {
    const on = (id, handler) => { document.getElementById(id).onclick = handler; };
    on('logbook-line', () => openLogbookDay(logbookLine.day));
    on('logbook-prev', () => openLogbookDay(shiftDay(logbookDay, -1)));
    on('logbook-next', () => openLogbookDay(shiftDay(logbookDay, 1)));
    on('btn-logbook-close', dismissLogbook);
    on('logbook-discard', discardLogbookDraft);
    const form = document.getElementById('logbook-form');
    form.onsubmit = saveLogbook;
    form.oninput = typedInLogbook;
    form.onkeydown = (e) => {
        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) form.requestSubmit();
    };
}
