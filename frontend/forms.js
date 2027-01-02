// The task, project and template forms.
// Shares the globals of app.js and the other scripts.

// ================= MODALS & EVENTS MANAGERS =================

let sectionsRequest = 0;

async function updateSectionsDropdownForProject(projectName, selectedSection = 'Default') {
    const select = document.getElementById('task-input-section');
    const group = document.getElementById('task-section-group');
    if (!select) return;

    const isInbox = !projectName || projectName.trim().toLowerCase() === 'inbox';
    if (group) {
        group.style.display = isInbox ? 'none' : 'flex';
    }

    const request = ++sectionsRequest;
    select.innerHTML = '';
    if (isInbox) {
        // The field is hidden, but what it holds is what gets saved.
        const opt = document.createElement('option');
        opt.value = opt.textContent = selectedSection || 'Default';
        select.appendChild(opt);
        return;
    }
    // What is already known, so that a save made before the answer keeps the choice
    const known = state.projects.find(p => p.name === projectName)?.sections || [];
    for (const name of new Set(['Default', ...known, selectedSection || 'Default'])) {
        select.appendChild(new Option(name, name));
    }
    select.value = select.dataset.chosen = selectedSection || 'Default';
    
    // Without an answer, those the projects were last read with
    let sections = known.length ? known : ['Default'];
    if (projectName) {
        try {
            const res = await read(`/projects/${encodeURIComponent(projectName)}/sections`);
            const fetched = await res.json();
            if (Array.isArray(fetched) && fetched.length > 0) {
                sections = fetched;
            }
        } catch (err) {
            console.error("Error fetching sections for project dropdown:", err);
        }
        // Another project was picked meanwhile, and the field is that one's now.
        if (document.getElementById('task-input-project').value !== projectName) return;
    }
    // Asked for again meanwhile
    if (request !== sectionsRequest) return;
    // One picked by hand while waiting stays picked
    selectedSection = select.value || selectedSection;
    select.innerHTML = '';
    
    if (!sections.includes('Default')) {
        sections.unshift('Default');
    }
    
    if (selectedSection && !sections.includes(selectedSection)) {
        sections.push(selectedSection);
    }
    
    sections.forEach(s => {
        const opt = document.createElement('option');
        opt.value = s;
        opt.textContent = s;
        if (s === selectedSection) opt.selected = true;
        select.appendChild(opt);
    });
    
    const createOpt = document.createElement('option');
    createOpt.value = '__create_new_section__';
    createOpt.textContent = '+ Create New Section...';
    select.appendChild(createOpt);

    select.value = select.dataset.chosen = selectedSection || 'Default';
}

// The form can be opened before the projects have come: then it offers those that are known of.
// The Inbox is offered without an Inbox.md too: saving a task there makes the note.
function fillProjectSelect(chosen) {
    const listed = state.projects.map(p => p.name);
    const names = listed.includes('Inbox') ? listed
        : [...new Set(['Inbox', ...(listed.length ? listed
            : [...state.tasks.map(t => t.project), ...(chosen ? [chosen] : [])])])];
    document.getElementById('task-input-project').replaceChildren(
        ...names.map(name => new Option(name, name, false, name === chosen)));
}

async function openAddTaskModal(defaultDate = null, project = null, section = 'Default') {
    newForm('task');
    document.getElementById('task-new-comment-input').value = '';
    showFormError('task-form-error', '');
    document.getElementById('task-modal-title').textContent = "Add Task";
    document.getElementById('task-open-actions').hidden = true;
    document.getElementById('task-input-id').value = '';
    document.getElementById('task-input-title').value = '';
    quickAddTitle = null;
    quickAddKept.clear();
    chipWords.clear();
    setQuickAdd(true); // only a new title is read
    const onToday = !state.activeProject && state.activeView === 'today';
    document.getElementById('task-input-due').value = defaultDate || (onToday ? getTodayISO() : '');
    
    const dueTimeEl = document.getElementById('task-input-due-time');
    const isDeadlineEl = document.getElementById('task-input-is-deadline');
    if (dueTimeEl) dueTimeEl.value = '';
    if (isDeadlineEl) isDeadlineEl.checked = false;
    document.getElementById('task-input-deadline-date').value = '';
    
    document.getElementById('task-input-priority').value = '4';
    document.getElementById('task-input-recurring').value = '';
    document.getElementById('task-input-duration').value = '';
    document.getElementById('task-input-labels').value = '';
    
    // Hide comment editor block for new tasks
    document.getElementById('modal-comments-block').style.display = 'none';
    document.getElementById('modal-subtasks-block').hidden = true;
    
    // Populate projects select
    const projSelect = document.getElementById('task-input-project');
    fillProjectSelect(project || state.activeProject);
    
    // Fetch and populate sections dropdown based on the active/selected project
    const currentProj = projSelect.value || (state.projects[0] ? state.projects[0].name : 'Inbox');
    updateSectionsDropdownForProject(currentProj, section); // the form does not wait for the answer
    
    setSubtaskParent(null);
    setMoreOptions();
    showDialog('task-modal');
    taskFormAsOpened = taskFormValues();
    openOverlay('task', dismissTaskModal);
    document.getElementById('task-input-title').focus();
}

// The task the add form makes a child of, or null. It then has its parent's project and section.
let subtaskParent = null;

function setSubtaskParent(task) {
    subtaskParent = task;
    const line = document.getElementById('task-form-parent');
    line.hidden = !task;
    line.textContent = task ? `Under \u201c${task.title}\u201d` : '';
    for (const id of ['task-input-project', 'task-input-section']) document.getElementById(id).disabled = Boolean(task);
    if (!task) return;
    document.getElementById('task-modal-title').textContent = 'Add Subtask';
    quickAddKept.add('project').add('section'); // words for them stay in the title
    document.getElementById('task-form').scrollTop = 0; // the open task may have been scrolled down
}

function openAddSubtaskModal(parent) {
    if (notSentYet(parent, 'subtask')) return;
    openAddTaskModal(null, parent.project, parent.section || 'Default');
    setSubtaskParent(parent);
}

// Its subtasks, ticked ones too, each under its parent. One is opened by pressing it.
function renderModalSubtasks(task) {
    const under = idsWithSubtasks(task, state.tasks);
    const rows = nestSubtasks(state.tasks.filter(t =>
        t.project === task.project && !sameTask(t, task) && under.has(plainId(t.id))));
    const list = document.getElementById('modal-subtasks-list');
    list.replaceChildren(...rows.map(({ task: child, depth }) => {
        const item = document.createElement('li');
        item.style.paddingLeft = `${depth * 20}px`;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'subtask-item' + (child.completed ? ' completed' : '');
        button.textContent = child.title;
        if (child.completed) button.setAttribute('aria-label', `${child.title}, completed`);
        button.onclick = () => leaveOpenTask(child, now => openEditTaskModal(now.id));
        item.appendChild(button);
        return item;
    }));
    list.hidden = !rows.length;
    const add = document.getElementById('btn-add-subtask');
    add.hidden = task.completed;
    add.onclick = () => leaveOpenTask(task, openAddSubtaskModal);
    document.getElementById('modal-subtasks-block').hidden = task.completed && !rows.length;
}

// Closes the open task, asking first if it would lose changes, then acts on `task`.
function leaveOpenTask(task, act) {
    onOpenTask(task, now => {
        dismissTaskModal();
        if (!activeEditingTask) act(now);
    });
}

let activeEditingTask = null; // as it was when the form opened
let draftComments = []; // the form's comments, written only on Save

const TASK_FORM_FIELDS = {
    title: 'task-input-title',
    priority: 'task-input-priority',
    due_date: 'task-input-due',
    due_time: 'task-input-due-time',
    is_deadline: 'task-input-is-deadline',
    deadline_date: 'task-input-deadline-date',
    recurring: 'task-input-recurring',
    duration: 'task-input-duration',
    labels: 'task-input-labels',
    project: 'task-input-project',
    section: 'task-input-section',
};

function readTaskForm() {
    return Object.fromEntries(Object.entries(TASK_FORM_FIELDS).map(([field, id]) => {
        const input = document.getElementById(id);
        return [field, input.type === 'checkbox' ? input.checked : input.value];
    }));
}

function writeTaskForm(form) {
    let projectChanged = false;
    for (const [field, id] of Object.entries(TASK_FORM_FIELDS)) {
        const input = document.getElementById(id);
        if (field === 'section') { // its choices are the project's, so it is set with them
            if (projectChanged || input.value !== form.section) {
                updateSectionsDropdownForProject(form.project, form.section || 'Default');
            }
        } else if (input.type === 'checkbox') input.checked = form[field];
        // A project made since the form opened is not among its choices yet
        else if (field === 'project' && form[field] && ![...input.options].some(o => o.value === form[field])) {
            input.add(new Option(form[field], form[field], false, true));
            projectChanged = true;
        }
        else if (input.value !== String(form[field] ?? '')) {
            input.value = form[field] ?? '';
            // The sections offered are those of the chosen project
            if (field === 'project') projectChanged = true;
        }
    }
}

// A title that is a name, not shortcuts, until it is edited (an Oath's)
let quickAddTitle = null;

// The words of the title that were tapped to be left as text, and the title they are places in
let quickAddPlain = { words: [], title: '' };

function plainWords() {
    const title = document.getElementById('task-input-title').value;
    if (title !== quickAddPlain.title) {
        quickAddPlain = { words: movePlainWords(quickAddPlain.words, quickAddPlain.title, title), title };
    }
    return quickAddPlain.words;
}

// A tap on a coloured word of the title leaves it as text. Changing the word has it read again.
function leaveTappedWord({ clientX }) {
    const input = document.getElementById('task-input-title');
    if (input.selectionStart !== input.selectionEnd) return; // text was selected
    const tapped = [...document.querySelectorAll('#task-title-words [data-kind]')].findIndex((box) => {
        const { left, right } = box.getBoundingClientRect();
        return clientX >= left && clientX <= right;
    });
    if (tapped < 0) return;
    const { start, end } = quickAddWords(input.value, quickAddKept, formWithoutTitle().project, plainWords())[tapped];
    const word = input.value.slice(start, end);
    // The note itself reads a bare #word as a label, but not one in quotes
    if (word.startsWith('#')) input.setRangeText(`"${word}"`, start, end, 'end');
    else plainWords().push({ start, end });
    // Its chip adds it anew, and does not take this one out
    for (const [field, written] of chipWords) if (written === word) chipWords.delete(field);
    if (quickAddFilled) {
        quickAddFilled.title = null;
        quickAddIntoForm(); // takes back what the word had set
    }
    updateQuickAddPreview();
}

// What the title has filled in: the title it was, what is left of it without its words, and the
// fields' values before and after. The title stays as typed while the form is open.
let quickAddFilled = null;

// The form without what the title filled in. A value changed since is the user's own.
function formWithoutTitle() {
    const form = readTaskForm();
    for (const [field, { before, after }] of Object.entries(quickAddFilled?.fields || {})) {
        if (form[field] === after) form[field] = before;
    }
    return form;
}

function setQuickAddTitle(title) {
    quickAddTitle = title;
    drawTitleWords();
}

// Off in the edit form, and for a title shared from another app
let quickAddOn = true;

function setQuickAdd(on) {
    quickAddOn = on;
    quickAddFilled = null;
    quickAddPlain = { words: [], title: '' };
    document.querySelector('.task-protip').hidden = !on;
    document.getElementById('task-quick-add-chips').hidden = !on;
    showQuickAddPreview([]); // what the last title said
    drawTitleWords();
}

// Fields set by hand in the add form: words in the title do not replace them.
const quickAddKept = new Set();
// The word each kind of chip has put in the title, so the next tap can take it back
const chipWords = new Map();

function tapChip(input, { word, field }) {
    let title = input.value.trimEnd();
    // One edit at a time, for the words left as text to keep their places
    const write = (value) => { input.value = value; plainWords(); };
    write(title);
    const earlier = chipWords.get(field);
    chipWords.delete(field);
    // A tag chip adds another tag; the others have one value each
    const taken = earlier && field !== 'labels' && ` ${title} `.lastIndexOf(` ${earlier} `);
    if (typeof taken === 'number' && taken >= 0) {
        title = `${title.slice(0, Math.max(taken - 1, 0))}${title.slice(taken + earlier.length)}`.trim();
        write(title);
    }
    if (earlier !== word || field === 'labels') {
        title = `${title}${title ? ' ' : ''}${word}`;
        chipWords.set(field, word);
        quickAddKept.delete(field); // a tap is the newer choice
    }
    // Typing goes on as a new word, except right after the @
    write(title && !title.endsWith('@') ? `${title} ` : title);
}

// Drawn while typing only. Redrawing on blur would move the button being tapped.
function showQuickAddPreview(items) {
    const preview = document.getElementById('task-quick-add-preview');
    preview.hidden = !items.length;
    document.getElementById('task-quick-add-read').textContent = items.join(' · ');
}

// Colours the words of a new title that quick add will read, as they are typed. The field itself
// keeps the text: the same title is laid out behind it, where only the words' boxes show.
function drawTitleWords() {
    const input = document.getElementById('task-input-title');
    const title = input.value;
    const words = quickAddOn && title !== quickAddTitle
        ? quickAddWords(title, quickAddKept, formWithoutTitle().project, plainWords()) : [];
    const parts = [];
    let end = 0;
    for (const word of words) {
        const box = document.createElement('span');
        box.dataset.kind = word.kind;
        box.textContent = title.slice(word.start, word.end);
        parts.push(title.slice(end, word.start), box);
        end = word.end;
    }
    // Nothing to colour, nothing behind the field: the page would hold the title twice
    document.getElementById('task-title-words').replaceChildren(...(words.length ? [...parts, title.slice(end)] : []));
    followTitleScroll();
}

// A title longer than its field scrolls sideways, and its colours go along
function followTitleScroll() {
    document.getElementById('task-title-words').style.translate =
        `${-document.getElementById('task-input-title').scrollLeft}px`;
}

function updateQuickAddPreview() {
    drawTitleWords();
    if (!quickAddOn) return showQuickAddPreview([]);
    const form = formWithoutTitle();
    showQuickAddPreview(form.title === quickAddTitle ? [] : quickAddPreview(form, quickAddKept, plainWords()));
}

// Reads a new task's title into the other fields, in place of what it filled in before.
function quickAddIntoForm() {
    if (!quickAddOn) return;
    const shown = readTaskForm();
    const { title } = shown;
    if (title === quickAddTitle || title === quickAddFilled?.title) return;
    const form = formWithoutTitle();
    const result = applyQuickAdd(form, quickAddKept, plainWords());
    const fields = {};
    for (const [field, before] of Object.entries(form)) {
        const after = typeof before === 'boolean' ? result?.[field] : String(result?.[field] ?? '');
        if (result && field !== 'title' && after !== before) fields[field] = { before, after };
    }
    quickAddFilled = result && { title, left: result.title, fields };
    writeTaskForm({ ...(result || form), title });
    drawTitleWords();
    // Do not fold away a value the typed words just filled in.
    if (['due_time', 'is_deadline', 'recurring', 'duration', 'labels'].some(field => fields[field] && fields[field].after !== shown[field])) {
        document.getElementById('task-more-options').open = true;
    }
}

// A field set by hand replaces the title's words for it, and those typed later stay text.
function setByHand(field) {
    const input = document.getElementById('task-input-title');
    const form = formWithoutTitle();
    const words = () => quickAddWords(input.value, quickAddKept, form.project, plainWords());
    const isRead = quickAddOn && input.value !== quickAddTitle && applyQuickAdd(form, quickAddKept, plainWords());
    const before = isRead ? words() : [];
    quickAddKept.add(field);
    const left = isRead ? words() : [];
    const gone = before.filter(word => !left.some(({ start, end }) => start === word.start && end === word.end));
    if (!gone.length) return;
    const wasFilled = quickAddFilled?.title === input.value;
    quickAddPlain = tidyAround(gone.reduce((title, { start, end }) =>
        title.slice(0, start) + TAKEN.repeat(end - start) + title.slice(end), input.value), plainWords());
    input.value = quickAddPlain.title;
    if (!wasFilled) return; // read when the title is left, or on Save
    // What else those words had set stays, as the day of a time typed alone
    const result = applyQuickAdd(formWithoutTitle(), quickAddKept, plainWords());
    quickAddFilled.title = input.value;
    quickAddFilled.left = result.title;
    for (const [name, { before: old }] of Object.entries(quickAddFilled.fields)) {
        if (name === field || String(result[name]) === String(old)) delete quickAddFilled.fields[name];
    }
}

// The new task's title without the words that were read
function titleToSave() {
    const title = document.getElementById('task-input-title').value;
    return title === quickAddFilled?.title ? quickAddFilled.left : title.trim();
}

// A phone folds the less used fields away unless they already hold something.
function setMoreOptions(task = null) {
    document.getElementById('task-more-options').open = !isPhone() || Boolean(task && (
        deadlineFormTime(task) || task.deadline || task.recurring || task.duration
        || (task.labels && task.labels.length)
        || (task.project !== 'Inbox' && !['', 'Default', 'Tasks'].includes(task.section || ''))));
}

// The time the edit form shows for a task.
function deadlineFormTime(task) {
    if (task.due_time) return task.due_time;
    if (!task.deadline) return '';
    if (task.deadline.includes(' ')) return task.deadline.split(' ')[1];
    return task.deadline.includes(':') ? task.deadline : '';
}

// The deadline date the edit form shows: empty when the deadline is on the due date.
function deadlineFormDate(task) {
    const [date] = (task.deadline || '').split(' ');
    return date.includes('-') && date !== task.due_date ? date : '';
}

// The deadline to save. `task` is the one being edited, null for a new task.
function resolveDeadline(form, task) {
    const { is_deadline, due_date, due_time, deadline_date = null } = form;
    if (!is_deadline) return null;
    const join = (date, time) => [date, time].filter(Boolean).join(' ') || '23:59';
    if (!task || !task.deadline) return join(deadline_date || due_date, due_time);

    const ownDate = deadlineFormDate(task);
    const timeKept = due_time === (deadlineFormTime(task) || null);
    if (timeKept && due_date === (task.due_date || null) && (deadline_date || '') === ownDate) return task.deadline;

    const parts = task.deadline.split(' ');
    const oldDate = parts[0].includes('-') ? parts.shift() : null;
    const oldTime = parts[0] || null;
    // The time field edits the deadline's time unless it shows a due time of its own.
    const editsDeadline = !task.due_time || (!ownDate && task.due_time === oldTime);
    // A time alone belongs to whichever day the task is due.
    const date = deadline_date || (oldDate && (due_date || (!ownDate && oldDate)));
    return join(date, !timeKept && editsDeadline ? due_time : oldTime);
}

// The due time to save. Editing a task, the time field may show the time of a
// deadline on another day, which is not a due time.
function resolveDueTime(form, task) {
    const separate = form.is_deadline && task && !task.due_time && deadlineFormDate(task);
    return separate ? null : form.due_time;
}

async function openEditTaskModal(taskId) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task, 'edit')) return;
    
    newForm('task');
    activeEditingTask = structuredClone(task);
    draftComments = [...(task.comments || [])];
    document.getElementById('task-new-comment-input').value = '';
    
    showFormError('task-form-error', '');
    document.getElementById('task-modal-title').textContent = "Edit Task";
    setQuickAdd(false);
    document.getElementById('task-input-id').value = task.id;
    document.getElementById('task-input-title').value = task.title;
    document.getElementById('task-input-due').value = task.due_date || '';
    
    const dueTimeEl = document.getElementById('task-input-due-time');
    const isDeadlineEl = document.getElementById('task-input-is-deadline');
    
    if (dueTimeEl) dueTimeEl.value = deadlineFormTime(task);
    if (isDeadlineEl) isDeadlineEl.checked = Boolean(task.is_deadline || task.deadline);
    document.getElementById('task-input-deadline-date').value = deadlineFormDate(task);

    document.getElementById('task-input-priority').value = task.priority;
    document.getElementById('task-input-recurring').value = task.recurring || '';
    document.getElementById('task-input-duration').value = task.duration || '';
    document.getElementById('task-input-labels').value = task.labels ? task.labels.join(', ') : '';
    
    // Show comments block
    document.getElementById('modal-comments-block').style.display = 'flex';
    renderModalComments();
    
    fillProjectSelect(task.project);
    
    // Fetch and populate sections dropdown based on the task's project
    updateSectionsDropdownForProject(task.project, task.section || 'Default'); // not waited for either
    
    setSubtaskParent(null);
    renderModalSubtasks(task);
    setMoreOptions(task);
    showDialog('task-modal');
    taskFormAsOpened = taskFormValues();
    openOverlay('task', dismissTaskModal);
    document.getElementById('task-open-actions').hidden = false;
    document.getElementById('btn-task-complete').textContent = task.completed ? 'Reopen' : 'Complete';
    document.getElementById('btn-task-complete').onclick = () => onOpenTask(task, now => {
        // Asks first if closing would lose changes
        dismissTaskModal();
        if (!activeEditingTask) toggleTaskComplete(now.id);
    });
    // Delete asks its own question, and the form stays until the answer is yes
    document.getElementById('btn-task-delete').onclick = () => onOpenTask(task, now => {
        const form = activeEditingTask; // another, or none, once this form is left
        triggerDeleteTask(now.project, now.id, closeTaskModal, () => activeEditingTask === form);
    });
    // A finger opens a task to look at it: focusing the title would raise the keyboard over it
    const byFinger = window.matchMedia('(pointer: coarse)').matches;
    document.getElementById(byFinger ? 'btn-task-modal-close' : 'task-input-title').focus();
}

// A sync may have moved or removed the open task, so it is looked up again
function onOpenTask(task, act) {
    const now = state.tasks.find(t => t.id === task.id) || state.tasks.find(t => plainId(t.id) === plainId(task.id));
    if (now) return act(now);
    showToast(`\u201c${task.title}\u201d is no longer there`);
}

function renderModalComments() {
    const list = document.getElementById('modal-comments-list-items');
    list.innerHTML = '';
    
    if (draftComments.length === 0) {
        list.innerHTML = '<div class="input-tip">No comments yet. Write a note below!</div>';
        return;
    }
    
    draftComments.forEach((comment, i) => {
        const div = document.createElement('div');
        div.className = 'comment-item';
        div.innerHTML = `
            <span class="comment-text"></span>
            <button type="button" class="btn-icon" title="Edit comment" aria-label="Edit comment">
                <i class="fa-regular fa-pen-to-square"></i>
            </button>
            <button type="button" class="btn-icon" title="Delete comment" aria-label="Delete comment">
                <i class="fa-regular fa-trash-can"></i>
            </button>
        `;
        div.querySelector('.comment-text').textContent = comment;
        const [edit, remove] = div.querySelectorAll('button');
        edit.onclick = () => {
            const text = prompt('Edit comment:', comment)?.trim();
            if (!text) return;
            draftComments[i] = text;
            renderModalComments();
        };
        remove.onclick = () => {
            draftComments.splice(i, 1);
            renderModalComments();
            // The next comment's, or else what adds one: a field would raise the phone's keyboard
            const next = list.querySelectorAll('[aria-label="Delete comment"]');
            (next[Math.min(i, next.length - 1)] || document.getElementById('btn-add-modal-comment')).focus();
        };
        list.appendChild(div);
    });
}

// An error shown inside a form, above its buttons. An empty message hides it.
function showFormError(id, message) {
    const el = document.getElementById(id);
    el.textContent = message;
    el.hidden = !message;
}

// Each opening of a form is a new instance. A save closes only the one it was sent from, and
// that one cannot be dismissed until the server has answered.
const forms = Object.fromEntries(['task', 'project', 'span', 'categories', 'plan', 'template', 'logbook']
    .map(name => [name, { opened: 0, saving: null }]));

function isSaving(name) {
    return forms[name].saving === forms[name].opened;
}

function newForm(name) {
    forms[name].opened++;
    forms[name].newId = forms[name].firstSent = null;
    document.querySelector(`#${name}-form [type="submit"]`).disabled = false;
}

// Marks the open form as saving. The answer says whether it is still the one on screen.
function startSaving(name) {
    const instance = forms[name].opened;
    const button = document.querySelector(`#${name}-form [type="submit"]`);
    forms[name].saving = instance;
    button.disabled = true;
    showFormError(`${name}-form-error`, '');
    return () => {
        if (forms[name].opened !== instance) return false;
        forms[name].saving = null;
        button.disabled = false;
        return true;
    };
}

// What the task form holds, to tell whether closing it would lose something.
let taskFormAsOpened = '';

function taskFormValues() {
    const extra = ['task-input-project', 'task-input-section', 'task-new-comment-input']
        .map(id => document.getElementById(id).value);
    const comments = document.getElementById('task-input-id').value ? draftComments : [];
    return JSON.stringify([readTaskForm(), comments, ...extra]);
}

// Closing by hand (Escape, backdrop, Cancel, Back) asks before it drops changes. Back has
// taken the overlay off the stack by then, so a refusal puts it on again.
function dismiss(name, changed, close) {
    const saving = isSaving(name);
    if (!saving && (!changed() || confirm('Discard your unsaved changes?'))) close();
    else openOverlay(name, () => dismiss(name, changed, close));
}

function dismissTaskModal() {
    dismiss('task', () => taskFormValues() !== taskFormAsOpened, closeTaskModal);
}

function dismissProjectModal() {
    dismiss('project', () => Boolean(document.getElementById('project-input-name').value.trim()), closeProjectModal);
}

function dismissTemplateModal() {
    dismiss('template', () => Boolean(document.getElementById('template-input-project').value.trim()), closeTemplateModal);
}

function closeTemplateModal() {
    hideDialog('template-modal');
    closeOverlay('template');
}

// Offers "Start from a template" in the new project form once one has been saved.
let templateNames = [];

async function offerTemplates() {
    const button = document.getElementById('btn-from-template');
    button.hidden = true;
    try {
        const res = await fetch(`${API_BASE}/templates`);
        templateNames = res.ok ? await res.json() : [];
    } catch (err) {
        console.error("Error listing the templates:", err);
        templateNames = [];
    }
    button.hidden = !templateNames.length;
}

function openTemplateModal() {
    if (isSaving('project')) return; // that save still owns its form
    const name = document.getElementById('project-input-name').value;
    closeProjectModal();
    document.getElementById('template-select-file')
        .replaceChildren(...templateNames.map(template => new Option(template, template))); // keeps every space
    document.getElementById('template-input-project').value = name;
    newForm('template');
    showFormError('template-form-error', '');
    showDialog('template-modal');
    openOverlay('template', dismissTemplateModal);
    document.getElementById('template-input-project').focus();
}

// Sends the form that makes a project, shows a refusal in it, and opens the new project.
async function createProject(form, path, body, name, close) {
    if (isSaving(form)) return;
    const finishSaving = startSaving(form);
    await finishDeletions();
    const result = await sendChange(path, body);
    const stillOpen = finishSaving();
    if (result.error) {
        const message = `The project was not created: ${result.error}.`;
        if (stillOpen) showFormError(`${form}-form-error`, message);
        else reportChanges(null, message);
        return;
    }
    if (stillOpen) close();
    reportChanges(`Created \u201c${name}\u201d`);
    await syncAllData();
    if (stillOpen) switchView('project', name);
}

async function createFromTemplate(e) {
    e.preventDefault();
    const template_name = document.getElementById('template-select-file').value;
    const name = document.getElementById('template-input-project').value.trim();
    if (!template_name || !name) return;
    await createProject('template', '/templates/import', { template_name, project_name: name },
        name, closeTemplateModal);
}

// Escape and a press on the backdrop close the form they belong to.
function setupDialogDismissal() {
    const dialogs = {
        task: ['task-modal', dismissTaskModal], project: ['project-modal', dismissProjectModal],
        span: ['span-modal', dismissSpanForm], categories: ['categories-modal', dismissCategories],
        plan: ['plan-modal', dismissYearPlan], template: ['template-modal', dismissTemplateModal],
        logbook: ['logbook-modal', dismissLogbook],
    };
    Object.values(dialogs).forEach(([id, dismissIt]) => {
        const modal = document.getElementById(id);
        let pressed = null; // a drag that ends on the backdrop is not a press on it
        modal.addEventListener('mousedown', e => { pressed = e.target; });
        modal.addEventListener('click', e => {
            if (e.target === modal && pressed === modal) dismissIt();
        });
    });
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !e.isComposing) dialogs[overlays.at(-1)?.name]?.[1]();
    });
}

// Whether the edited task may be written: asks first when it was changed or removed after the
// form opened, by Obsidian or another device. False to not save. Else the copy to send as the one
// the edits were made on, or null when the user chose to write the whole form over what is there.
async function mayOverwrite(opened) {
    let current;
    try {
        const res = await fetch(`${API_BASE}/tasks`, { signal: AbortSignal.timeout(8000) });
        if (!res.ok) return opened;
        current = (await res.json()).find(t => sameTask(t, opened));
    } catch (err) {
        console.error("Error checking the task:", err);
        return opened;
    }
    if (!current) {
        return confirm('This task is no longer there: it was completed or deleted since you opened it. Save it anyway?') && null;
    }
    // An ID's mark comes and goes with other notes: that is no change to this task.
    const asOpened = { ...asRead(current), id: opened.id, parent_id: opened.parent_id,
        loaded_from: opened.loaded_from, loaded_recurring: opened.loaded_recurring };
    if (plainId(current.parent_id) === plainId(opened.parent_id)
            && JSON.stringify(asOpened) === JSON.stringify(opened)) return opened;
    return confirm('This task was changed somewhere else since you opened it. Save over those changes?') && null;
}

function closeTaskModal() {
    hideDialog('task-modal');
    activeEditingTask = null;
    closeOverlay('task');
    if (shownShare) storeShares(waitingShares().slice(1));
    shownShare = false;
    shareNote = '';
}

function closeProjectModal() {
    hideDialog('project-modal');
    closeOverlay('project');
}

// ----------------- BACKUP RESTORE HANDLER -----------------

function syncDeadlineInputs() {
    const hasDeadline = document.getElementById('task-input-has-deadline');
    const deadlineTime = document.getElementById('task-input-deadline-time');
    const dueInput = document.getElementById('task-input-due');
    const hiddenDeadline = document.getElementById('task-input-deadline');
    
    if (!hasDeadline || !deadlineTime || !dueInput || !hiddenDeadline) return;
    
    if (hasDeadline.checked) {
        deadlineTime.style.display = 'block';
        
        let timeVal = deadlineTime.value;
        if (!timeVal) {
            timeVal = '12:00';
            deadlineTime.value = '12:00';
        }
        
        let dueVal = dueInput.value;
        if (!dueVal) {
            dueVal = getTodayISO();
            dueInput.value = dueVal;
        }
        
        hiddenDeadline.value = `${dueVal} ${timeVal}`;
    } else {
        deadlineTime.style.display = 'none';
        hiddenDeadline.value = '';
    }
}
