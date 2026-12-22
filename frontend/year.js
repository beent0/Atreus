// ================= THE YEAR =================
// All twelve months at once, for spans, the Great Deed, Raids, Oaths and hard deadlines.
// Loaded after app.js, whose state, dates, overlays, forms and toast it uses.
const MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
    'September', 'October', 'November', 'December'];
const MONTH_PAIRS = ['Jan–Feb', 'Mar–Apr', 'May–Jun', 'Jul–Aug', 'Sep–Oct', 'Nov–Dec'];
const KIND_NAMES = { span: 'Span', raid: 'Raid', deed: 'Great Deed', oath: 'Oath' };
const KIND_ICONS = { raid: 'fa-flag', deed: 'fa-gem' };
const CATEGORY_COLORS = {
    fjord: 'Blue', pine: 'Green', heather: 'Purple', copper: 'Copper',
    ice: 'Ice', rose: 'Rose', moss: 'Moss', stone: 'Grey',
};
const YEAR_COLUMNS = 37; // a month of 31 days that starts on the last weekday
const MAX_LANES = 3;
const YEAR_HIDDEN_KEY = 'atreus_year_hidden';

// ----------------- Dates and layout, without the page -----------------
function monthDays(year, month) {
    const total = new Date(year, month, 0).getDate();
    const prefix = `${year}-${String(month).padStart(2, '0')}`;
    return Array.from({ length: total }, (_, i) => `${prefix}-${String(i + 1).padStart(2, '0')}`);
}

function weekdayColumn(iso, mondayStart) {
    const day = new Date(`${iso}T00:00`).getDay();
    return mondayStart ? (day + 6) % 7 : day;
}

// A month as one row of days under their weekdays; null where there is no day.
function monthRow(year, month, mondayStart, columns = YEAR_COLUMNS) {
    const days = monthDays(year, month);
    const lead = Array(weekdayColumn(days[0], mondayStart)).fill(null);
    const row = [...lead, ...days];
    return [...row, ...Array(Math.max(0, columns - row.length)).fill(null)];
}

function monthWeeks(year, month, mondayStart) {
    const row = monthRow(year, month, mondayStart, 0);
    const weeks = [];
    for (let i = 0; i < row.length; i += 7) {
        weeks.push([...row.slice(i, i + 7), ...Array(Math.max(0, i + 7 - row.length)).fill(null)]);
    }
    return weeks;
}

// Stacks what falls in a row of days into lanes. What finds no lane is counted in `more`,
// one entry for each run of days that hides something.
function layoutRow(days, items, maxLanes = MAX_LANES) {
    const placed = items.filter(item => item.first).map(item => {
        const covered = days.flatMap((day, i) => (day && item.first <= day && day <= item.last ? [i] : []));
        return { item, start: covered[0], end: covered.at(-1) };
    }).filter(bar => bar.start !== undefined)
        .sort((a, b) => a.start - b.start || b.end - a.end || a.item.title.localeCompare(b.item.title));
    const laneEnds = [];
    const bars = [];
    const hidden = [];
    for (const bar of placed) {
        let lane = laneEnds.findIndex(end => end < bar.start);
        if (lane === -1) lane = laneEnds.length;
        if (lane >= maxLanes) {
            hidden.push(bar);
            continue;
        }
        laneEnds[lane] = bar.end;
        bars.push({ ...bar, lane });
    }
    const more = [];
    for (const bar of hidden) { // in order of their start
        const run = more.at(-1);
        if (run && bar.start <= run.end) {
            run.end = Math.max(run.end, bar.end);
            run.count++;
        } else {
            more.push({ start: bar.start, end: bar.end, count: 1 });
        }
    }
    return { bars, more, lanes: laneEnds.length };
}

function formatRange(first, last) {
    const [y1, m1, d1] = first.split('-').map(Number);
    const [y2, m2, d2] = last.split('-').map(Number);
    if (first === last) return `${d1} ${MONTHS_SHORT[m1 - 1]}`;
    if (y1 === y2 && m1 === m2) return `${d1}–${d2} ${MONTHS_SHORT[m1 - 1]}`;
    return `${d1} ${MONTHS_SHORT[m1 - 1]} – ${d2} ${MONTHS_SHORT[m2 - 1]}`;
}

function describeDays(item) {
    return formatRange(item.first, item.last) + (item.pencilled ? ', pencilled in' : '');
}

function deadlinesByDay(tasks) {
    const days = new Map();
    for (const task of tasks) {
        const day = !task.completed && deadlineDay(task);
        if (day) days.set(day, [...(days.get(day) || []), task]);
    }
    return days;
}

// ----------------- What is on screen -----------------
let yearShown = null;
let yearMonth = null;   // the month open on a phone, 1 to 12
let yearPlan = null;    // the server's last answer: {year, items, categories}
let yearFailed = false;
let yearAsked = 0;      // answers to anything but the last question are dropped
let yearPick = null;    // the first day tapped, while the last one is awaited
let yearDrag = null;    // {from, to} while the mouse selects days
let yearDrawn = '';     // what the page shows, so that a sync that changes nothing keeps the focus
let yearHidden = new Set(readHiddenCategories());

function readHiddenCategories() {
    try {
        return JSON.parse(localStorage.getItem(YEAR_HIDDEN_KEY)) || [];
    } catch {
        return [];
    }
}

function setCategoryHidden(name, hide) {
    if (hide) yearHidden.add(name);
    else yearHidden.delete(name);
    localStorage.setItem(YEAR_HIDDEN_KEY, JSON.stringify([...yearHidden]));
    const focused = document.activeElement?.closest('.year-category')?.dataset.name;
    drawYear();
    if (focused) [...document.querySelectorAll('.year-category')].find(b => b.dataset.name === focused)?.focus();
}

function renderYear() {
    if (yearShown === null) yearShown = new Date().getFullYear();
    drawYear();
    refreshYear();
}

let yearLatest = null; // the last question sent: { asked, answer }

// Done when the newest question is answered, also one that a sync asked after this.
function refreshYear() {
    const asked = ++yearAsked;
    const answer = askYear(asked);
    yearLatest = { asked, answer };
    return answer;
}

async function askYear(asked) {
    let plan = null;
    try {
        const res = await fetch(`${API_BASE}/year/${yearShown}`, { signal: AbortSignal.timeout(8000) });
        if (!res.ok) throw new Error(`year: HTTP ${res.status}`);
        plan = await res.json();
    } catch (err) {
        console.error("Error fetching the year:", err);
    }
    if (asked !== yearAsked) {
        if (yearLatest.asked > asked) await yearLatest.answer;
        return;
    }
    yearFailed = !plan;
    if (plan) yearPlan = plan;
    if (state.activeView === 'year') drawYear();
}

function showYear(year, month = yearMonth) {
    yearShown = year;
    yearMonth = month;
    renderYear();
}

// A deleted item is gone from the server; an answer asked for before that may still list it.
function forgetYearItem(item) {
    yearAsked++;
    if (yearPlan) yearPlan.items = yearPlan.items.filter(i => i.id !== item.id || i.year !== item.year);
}

// What the server says it saved, for the time until the year is read again.
function keepYearItem(item) {
    if (yearPlan) yearPlan.items = [...yearPlan.items.filter(i => i.id !== item.id || i.year !== item.year), item];
}

function yearItems() {
    if (!yearPlan || yearPlan.year !== yearShown) return [];
    const going = [...deleting].map(entry => entry.yearItem).filter(Boolean);
    return yearPlan.items.filter(i => !going.some(g => g.id === i.id && g.year === i.year));
}

function categoryColor(name) {
    return yearPlan?.categories.find(c => c.name === name)?.color || 'stone';
}

function make(tag, className = '', text = '') {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text) element.textContent = text;
    if (tag === 'button') element.type = 'button';
    return element;
}

function icon(name) {
    const i = make('i', `fa-solid ${name}`);
    i.setAttribute('aria-hidden', 'true');
    return i;
}

function drawYear() {
    if (yearDrag) return; // drawn again when the mouse lets go
    const phone = isPhone();
    if (!phone && yearMonth) {
        closeYearMonth();
        return;
    }
    const mondayStart = state.settings?.week_start === 'monday';
    const today = getTodayISO();
    const items = yearItems();
    const shown = items.filter(i => i.kind !== 'oath' && !yearHidden.has(i.category));
    const deadlines = deadlinesByDay(state.tasks);
    const drawing = JSON.stringify([yearShown, yearMonth, yearPick, yearFailed, phone, mondayStart, today, items,
        yearPlan?.categories, yearPlan?.year, [...yearHidden], [...deadlines].map(([d, t]) => [d, t.map(x => [x.id, x.title])])]);
    if (drawing === yearDrawn) return;
    yearDrawn = drawing;

    document.getElementById('view-year').classList.toggle('month-open', Boolean(yearMonth));
    drawYearToolbar(today);
    drawYearFeats(items.filter(i => i.year === yearShown));
    const board = document.getElementById('year-board');
    board.innerHTML = '';
    board.className = phone && !yearMonth ? 'year-overview' : 'year-grid';
    if (phone && !yearMonth) {
        for (let month = 1; month <= 12; month++) {
            board.appendChild(miniMonth(month, mondayStart, shown, deadlines, today));
        }
        return;
    }
    const rows = yearMonth
        ? monthWeeks(yearShown, yearMonth, mondayStart).map(days => ({ days }))
        : MONTHS_SHORT.map((label, i) => ({ label, days: monthRow(yearShown, i + 1, mondayStart) }));
    board.classList.toggle('one-month', Boolean(yearMonth));
    board.appendChild(weekdayRow(rows[0].days.length, mondayStart));
    rows.forEach(({ days, label }) => board.appendChild(dayRow(days, label, shown, deadlines, today)));
    growBars(board, `${yearShown}-${yearMonth}`);
}

function drawYearToolbar(today) {
    document.getElementById('year-title').textContent =
        yearMonth ? `${MONTHS_LONG[yearMonth - 1]} ${yearShown}` : String(yearShown);
    const step = yearMonth ? 'month' : 'year';
    document.getElementById('year-prev').setAttribute('aria-label', `Previous ${step}`);
    document.getElementById('year-next').setAttribute('aria-label', `Next ${step}`);
    document.getElementById('year-back').hidden = !yearMonth;

    const plan = document.getElementById('year-plan-next');
    const toPlan = yearToPlan(yearShown, today, yearPlan?.year === yearShown ? plannedItems() : null);
    plan.hidden = !toPlan || Boolean(yearMonth);
    if (toPlan) plan.textContent = `Plan ${toPlan}`;

    const hint = document.getElementById('year-hint');
    hint.hidden = !yearPick && !yearFailed;
    document.getElementById('year-hint-text').textContent = yearPick
        ? `Starts ${formatRange(yearPick, yearPick)}. Now tap the last day.`
        : 'Could not read the year from the server.';
    document.getElementById('year-hint-cancel').hidden = !yearPick;

    const list = document.getElementById('year-categories');
    list.innerHTML = '';
    for (const { name, color } of yearPlan?.categories || []) {
        const button = make('button', 'year-category');
        button.dataset.color = color;
        button.dataset.name = name;
        button.setAttribute('aria-pressed', String(!yearHidden.has(name)));
        button.title = yearHidden.has(name) ? `Show ${name}` : `Hide ${name}`;
        button.append(make('span', 'year-swatch'), name);
        button.onclick = () => setCategoryHidden(name, !yearHidden.has(name));
        list.appendChild(button);
    }
}

// The Great Deed, a Raid for every two months and an Oath for every quarter, empty until named.
function drawYearFeats(items) {
    const box = document.getElementById('year-feats');
    box.innerHTML = '';
    if (yearPlan?.year !== yearShown) return; // empty places would look unplanned
    const group = (title, className, slots) => {
        const section = make('section', `year-feat-group ${className}`);
        const filled = slots.filter(slot => slot.items.length).length;
        const heading = make('h4', '', title);
        if (slots.length > 1) heading.appendChild(make('span', '', `${filled} of ${slots.length}`));
        const row = make('div', 'year-feat-slots');
        for (const slot of slots) {
            if (!slot.items.length) row.appendChild(featButton(slot.label, null, slot.add));
            slot.items.forEach(item => row.appendChild(featButton(slot.label, item, () => openSpanForm({ item }))));
        }
        section.append(heading, row);
        box.appendChild(section);
    };
    const of = kind => items.filter(i => i.kind === kind);
    group('Great Deed', 'deed', [{
        label: 'The one big thing', items: of('deed'), add: () => openSpanForm({ kind: 'deed' }),
    }]);
    group('Raids', 'raids', MONTH_PAIRS.map((label, i) => ({
        label, items: of('raid').filter(r => r.months === i + 1),
        add: () => openSpanForm({ kind: 'raid', months: i + 1 }),
    })));
    group('Oaths', 'oaths', [1, 2, 3, 4].map(quarter => ({
        label: `Q${quarter}`, items: of('oath').filter(o => o.quarter === quarter),
        add: () => openSpanForm({ kind: 'oath', quarter }),
    })));
}

function featButton(label, item, onclick) {
    const button = make('button', `year-feat${item ? '' : ' empty'}`);
    button.append(make('span', 'year-feat-label', label));
    if (item) {
        button.dataset.color = categoryColor(item.category);
        button.append(make('span', 'year-feat-name', item.title));
        if (item.kind !== 'oath') {
            button.append(make('span', 'year-feat-date', item.first ? describeDays(item) : 'no date yet'));
        }
    } else {
        button.append(make('span', 'year-feat-name', '+ Name it'));
    }
    button.onclick = onclick;
    return button;
}

function weekdayRow(columns, mondayStart) {
    const row = make('div', 'year-row year-weekdays');
    row.setAttribute('aria-hidden', 'true');
    const letters = mondayStart ? 'MTWTFSS' : 'SMTWTFS';
    const cells = make('div', 'year-cells');
    cells.style.setProperty('--columns', columns);
    for (let i = 0; i < columns; i++) cells.appendChild(make('span', '', letters[i % 7]));
    row.append(make('span', 'year-row-label'), cells);
    return row;
}

function dayRow(days, label, items, deadlines, today) {
    const { bars, more, lanes } = layoutRow(days, items);
    const row = make('div', 'year-row');
    if (label) row.appendChild(make('span', 'year-row-label', label));
    const cells = make('div', 'year-cells');
    cells.style.setProperty('--columns', days.length);
    cells.style.setProperty('--lanes', Math.max(1, lanes + (more.length ? 1 : 0)));
    row.appendChild(cells);

    days.forEach((day, i) => {
        if (!day) return;
        const cell = make('div', 'year-day');
        cell.dataset.date = day;
        cell.style.gridColumn = i + 1;
        cell.appendChild(make('span', 'year-day-number', String(Number(day.slice(8)))));
        cell.classList.toggle('weekend', [0, 6].includes(new Date(`${day}T00:00`).getDay()));
        cell.classList.toggle('today', day === today);
        cell.classList.toggle('picked', day === yearPick);
        cells.appendChild(cell);
        const tasks = deadlines.get(day);
        if (tasks) {
            const mark = make('button', 'year-deadline');
            mark.style.gridColumn = i + 1;
            const names = tasks.map(t => t.title).join(', ');
            mark.title = `Deadline: ${names}`;
            mark.setAttribute('aria-label', `Deadline ${formatRange(day, day)}: ${names}`);
            mark.onclick = () => (tasks.length === 1 ? openEditTaskModal(tasks[0].id) : openYearDays(day, day));
            cells.appendChild(mark);
        }
    });
    for (const { item, start, end, lane } of bars) {
        const bar = make('button', `year-bar ${item.kind}`);
        bar.dataset.color = categoryColor(item.category);
        bar.dataset.item = `${item.year}-${item.id}`;
        bar.classList.toggle('pencilled', item.pencilled);
        bar.classList.toggle('from-before', item.first < days[start]);
        bar.classList.toggle('goes-on', item.last > days[end]);
        bar.style.gridColumn = `${start + 1} / ${end + 2}`;
        bar.style.gridRow = lane + 2;
        if (KIND_ICONS[item.kind]) bar.appendChild(icon(KIND_ICONS[item.kind]));
        bar.appendChild(make('span', '', item.title));
        const words = [item.title, formatRange(item.first, item.last)];
        if (item.kind !== 'span') words.push(KIND_NAMES[item.kind]);
        if (item.category) words.push(item.category);
        if (item.pencilled) words.push('pencilled in');
        bar.title = words.join(' · ');
        bar.setAttribute('aria-label', words.join(', '));
        bar.onclick = () => openSpanForm({ item });
        cells.appendChild(bar);
    }
    for (const { start, end, count } of more) {
        const button = make('button', 'year-more', `+${count}`);
        button.style.gridColumn = `${start + 1} / ${end + 2}`;
        button.style.gridRow = MAX_LANES + 2;
        button.setAttribute('aria-label', `${count} more, ${formatRange(days[start], days[end])}`);
        button.onclick = () => openYearDays(days[start], days[end]);
        cells.appendChild(button);
    }
    return row;
}

// A month of the phone's overview: colours only. A tap opens it.
function miniMonth(month, mondayStart, items, deadlines, today) {
    const button = make('button', 'year-mini');
    button.dataset.month = month;
    const grid = make('span', 'year-mini-days');
    const days = monthDays(yearShown, month);
    days.forEach((day, i) => {
        const cell = make('span');
        if (i === 0) cell.style.gridColumn = weekdayColumn(day, mondayStart) + 1;
        const item = items.find(s => s.first && s.first <= day && day <= s.last);
        if (item) {
            cell.dataset.color = categoryColor(item.category);
            cell.classList.toggle('pencilled', item.pencilled);
        }
        cell.classList.toggle('deadline', deadlines.has(day));
        cell.classList.toggle('today', day === today);
        grid.appendChild(cell);
    });
    const spans = items.filter(s => s.first && s.first <= days.at(-1) && s.last >= days[0]).length;
    const due = days.filter(day => deadlines.has(day)).length;
    button.setAttribute('aria-label', [MONTHS_LONG[month - 1], countOf(spans, 'span'),
        `deadlines on ${countOf(due, 'day')}`].join(', '));
    button.append(make('span', 'year-mini-name', MONTHS_SHORT[month - 1]), grid);
    button.onclick = () => openYearMonth(month);
    return button;
}

function monthTile(month) {
    return document.querySelector(`.year-mini[data-month="${month}"]`)?.getBoundingClientRect();
}

function openYearMonth(month) {
    const tile = monthTile(month);
    yearMonth = month;
    openOverlay('year-month', closeYearMonth); // so that Back returns to the overview
    drawYear();
    document.getElementById('view-viewport').scrollTop = 0;
    zoomBoard(document.getElementById('year-board'), tile, true);
}

function closeYearMonth() {
    if (!yearMonth) return;
    const month = yearMonth;
    yearMonth = null;
    yearPick = null;
    closeOverlay('year-month');
    if (state.activeView !== 'year') return;
    drawYear();
    zoomBoard(document.getElementById('year-board'), monthTile(month), false);
}

// The Year opens on the current one again.
function leaveYear() {
    closeYearMonth();
    yearShown = null;
    yearPick = null;
    yearDrawn = '';
    forgetBars();
}

function stepYear(by) {
    if (!yearMonth) {
        showYear(yearShown + by);
    } else {
        const month = yearMonth - 1 + by;
        showYear(yearShown + Math.floor(month / 12), (month + 12) % 12 + 1);
    }
    slideIn(document.getElementById('year-board'), by);
}

// ----------------- Choosing days -----------------
// The mouse drags over days. A finger scrolls, so it taps the first day and then the last.
function dayAt(x, y) {
    return document.elementsFromPoint(x, y).find(e => e.classList.contains('year-day'))?.dataset.date;
}

function markDragged() {
    const [first, last] = [yearDrag.from, yearDrag.to].sort();
    document.querySelectorAll('#year-board .year-day').forEach(cell =>
        cell.classList.toggle('picked', first <= cell.dataset.date && cell.dataset.date <= last));
}

function endDrag() {
    const drag = yearDrag;
    yearDrag = null;
    yearDrawn = '';
    drawYear();
    return drag;
}

function setupDayPicking() {
    const board = document.getElementById('year-board');
    let touch = false;
    board.addEventListener('pointerdown', (e) => {
        touch = e.pointerType === 'touch';
        const day = e.target.closest('.year-day');
        if (touch || !day || e.button !== 0) return;
        e.preventDefault(); // no text selection
        yearDrag = { from: day.dataset.date, to: day.dataset.date };
        markDragged();
    });
    document.addEventListener('pointermove', (e) => {
        const day = yearDrag && dayAt(e.clientX, e.clientY);
        if (!day || day === yearDrag.to) return;
        yearDrag.to = day;
        markDragged();
    });
    document.addEventListener('pointerup', () => {
        if (!yearDrag) return;
        const { from, to } = endDrag();
        const [first, last] = [from, to].sort();
        openSpanForm({ first, last });
    });
    document.addEventListener('pointercancel', () => yearDrag && endDrag());
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && yearDrag) endDrag();
    });
    board.addEventListener('click', (e) => {
        const day = e.target.closest('.year-day')?.dataset.date;
        if (!touch || !day) return;
        if (!yearPick) {
            yearPick = day;
            drawYear();
            return;
        }
        const [first, last] = [yearPick, day].sort();
        yearPick = null;
        drawYear();
        openSpanForm({ first, last });
    });
}

// ----------------- The days sheet: everything in a few days -----------------
function openYearDays(first, last) {
    document.getElementById('year-days-title').textContent = formatRange(first, last);
    const list = document.getElementById('year-days-list');
    list.innerHTML = '';
    const add = (text, detail, color, open) => {
        const button = make('button', 'year-days-item');
        button.dataset.color = color;
        button.append(make('span', 'year-swatch'), make('span', 'year-days-name', text), make('span', 'input-tip', detail));
        button.onclick = () => {
            closeYearDays();
            open();
        };
        list.appendChild(button);
    };
    yearItems().filter(i => i.first && i.first <= last && i.last >= first && !yearHidden.has(i.category))
        .forEach(item => add(item.title, describeDays(item), categoryColor(item.category),
            () => openSpanForm({ item })));
    for (const [day, tasks] of [...deadlinesByDay(state.tasks)].sort()) {
        if (day < first || day > last) continue;
        tasks.forEach(task => add(task.title, `deadline ${formatRange(day, day)}`, 'war', () => openEditTaskModal(task.id)));
    }
    document.getElementById('year-days-sheet').style.display = 'flex';
    openOverlay('year-days', closeYearDays);
}

function closeYearDays() {
    hideDialog('year-days-sheet');
    closeOverlay('year-days');
}

// ----------------- The form -----------------
let editingSpan = null; // the item as it was when the form opened
let spanFormAsOpened = '';

const SPAN_FIELDS = ['title', 'kind', 'first', 'last', 'category', 'months', 'quarter'];
const spanInput = name => document.getElementById(`span-input-${name}`);

function readSpanForm() {
    const form = Object.fromEntries(SPAN_FIELDS.map(name => [name, spanInput(name).value.trim()]));
    return { ...form, pencilled: spanInput('pencilled').checked };
}

function openSpanForm({ item = null, kind = 'span', first = '', last = '', months = null, quarter = null }) {
    editingSpan = item;
    const values = item || { title: '', kind, first, last, category: '', months, quarter, pencilled: false };
    const categories = spanInput('category');
    categories.innerHTML = '';
    const names = (yearPlan?.categories || []).map(c => c.name);
    // One since removed, or written by hand, stays as it is.
    if (values.category && !names.includes(values.category)) names.push(values.category);
    [['', 'None'], ...names.map(name => [name, name])].forEach(([value, text]) => categories.add(new Option(text, value)));

    SPAN_FIELDS.forEach(name => { spanInput(name).value = values[name] ?? ''; });
    if (!values.months) spanInput('months').value = '1';
    if (!values.quarter) spanInput('quarter').value = '1';
    spanInput('pencilled').checked = values.pencilled;
    const taken = yearItems().some(i => i.kind === 'deed' && i.year === yearShown && i.id !== item?.id);
    spanInput('kind').querySelector('[value="deed"]').disabled = taken;

    newForm('span');
    showFormError('span-form-error', '');
    document.getElementById('span-delete').hidden = !item;
    document.getElementById('span-to-task').hidden = item?.kind !== 'oath';
    updateSpanForm();
    document.getElementById('span-modal').style.display = 'flex';
    spanFormAsOpened = JSON.stringify(readSpanForm());
    openOverlay('span', dismissSpanForm);
    if (!item) spanInput('title').focus();
}

function updateSpanForm() {
    const { kind, first } = readSpanForm();
    const oath = kind === 'oath';
    document.getElementById('span-modal-title').textContent = `${editingSpan ? 'Edit' : 'New'} ${KIND_NAMES[kind]}`;
    document.getElementById('span-kind-group').hidden = oath;
    document.getElementById('span-dates-group').hidden = oath;
    document.getElementById('span-pencilled-group').hidden = oath || !first;
    document.getElementById('span-months-group').hidden = kind !== 'raid' || Boolean(first);
    document.getElementById('span-quarter-group').hidden = !oath;
    document.getElementById('span-dates-tip').hidden = kind === 'span' || oath;
    spanInput('first').required = kind === 'span';
}

function closeSpanForm() {
    hideDialog('span-modal');
    editingSpan = null;
    closeOverlay('span');
}

function dismissSpanForm() {
    dismiss('span', () => JSON.stringify(readSpanForm()) !== spanFormAsOpened, closeSpanForm);
}

async function submitSpanForm(e) {
    e.preventDefault();
    if (isSaving('span')) return;
    const form = readSpanForm();
    const body = {
        id: editingSpan?.id ?? null, year: editingSpan?.year ?? yearShown, kind: form.kind, title: form.title,
        first: form.first || null, last: form.last || form.first || null, category: form.category || null,
        pencilled: form.pencilled && Boolean(form.first),
        months: form.kind === 'raid' ? Number(form.months) : null,
        quarter: form.kind === 'oath' ? Number(form.quarter) : null,
    };
    const stillOpen = startSaving('span');
    const { error } = await sendChange('/year/items', body);
    const open = stillOpen();
    if (error && open) showFormError('span-form-error', `Could not save: ${error}`);
    else reportChanges(`Saved \u201c${body.title}\u201d`, error && `Could not save \u201c${body.title}\u201d: ${error}`);
    if (error) return;
    if (open) closeSpanForm();
    if (yearHidden.has(body.category)) setCategoryHidden(body.category, false); // or it would seem lost
    await refreshYear();
}

function deleteSpan() {
    const item = editingSpan;
    if (isSaving('span')) return;
    closeSpanForm();
    deleteWithUndo({ url: `/year/${item.year}/items/${item.id}`, name: `\u201c${item.title}\u201d`,
        covers: () => false, yearItem: item });
}

// An Oath is only a name here; keeping it is the work of a repeating task.
async function makeOathTask() {
    const { title, quarter } = readSpanForm();
    const start = `${editingSpan.year}-${String((quarter - 1) * 3 + 1).padStart(2, '0')}-01`;
    closeSpanForm();
    await openAddTaskModal(start > getTodayISO() ? start : getTodayISO());
    document.getElementById('task-input-title').value = title;
    document.getElementById('task-input-recurring').value = 'every day';
    document.getElementById('task-more-options').open = true;
}

// ----------------- Categories -----------------
let categoriesAsOpened = '';

function readCategories() {
    return [...document.querySelectorAll('#year-categories-list .year-category-row')].map(row => ({
        name: row.querySelector('input').value.trim(),
        color: row.querySelector('select').value,
        was: row.dataset.was || null,
    }));
}

function addCategoryRow({ name = '', color = 'stone' } = {}) {
    const row = make('div', 'year-category-row');
    row.dataset.was = name;
    row.dataset.color = color;
    const input = make('input', 'form-control');
    input.value = name;
    input.required = true;
    input.setAttribute('aria-label', 'Category name');
    const select = make('select', 'form-control');
    select.setAttribute('aria-label', 'Colour');
    Object.entries(CATEGORY_COLORS).forEach(([value, text]) => select.add(new Option(text, value)));
    select.value = color;
    select.onchange = () => { row.dataset.color = select.value; };
    const remove = make('button', 'btn-icon');
    remove.setAttribute('aria-label', `Remove ${name || 'this category'}`);
    remove.appendChild(icon('fa-xmark'));
    remove.onclick = () => row.remove();
    row.append(make('span', 'year-swatch'), input, select, remove);
    document.getElementById('year-categories-list').appendChild(row);
    return input;
}

function openCategories() {
    if (!yearPlan) return;
    document.getElementById('year-categories-list').innerHTML = '';
    yearPlan.categories.forEach(addCategoryRow);
    newForm('categories');
    showFormError('categories-form-error', '');
    document.getElementById('categories-modal').style.display = 'flex';
    categoriesAsOpened = JSON.stringify(readCategories());
    openOverlay('categories', dismissCategories);
}

function closeCategories() {
    hideDialog('categories-modal');
    closeOverlay('categories');
}

function dismissCategories() {
    dismiss('categories', () => JSON.stringify(readCategories()) !== categoriesAsOpened, closeCategories);
}

async function submitCategories(e) {
    e.preventDefault();
    if (isSaving('categories')) return;
    const categories = readCategories();
    const stillOpen = startSaving('categories');
    const { error } = await sendChange('/year/categories', { categories }, 'PUT');
    const open = stillOpen();
    if (error && open) showFormError('categories-form-error', `Could not save: ${error}`);
    else reportChanges('Saved the categories', error && `Could not save the categories: ${error}`);
    if (error) return;
    if (open) closeCategories();
    const hidden = new Set(categories.filter(c => c.was && yearHidden.has(c.was)).map(c => c.name));
    yearHidden = hidden;
    localStorage.setItem(YEAR_HIDDEN_KEY, JSON.stringify([...hidden]));
    await refreshYear();
}

function setupYear() {
    const on = (id, handler) => { document.getElementById(id).onclick = handler; };
    on('year-prev', () => stepYear(-1));
    on('year-next', () => stepYear(1));
    on('year-back', closeYearMonth);
    on('year-add', () => openSpanForm({}));
    on('year-edit-categories', openCategories);
    on('year-hint-cancel', () => {
        yearPick = null;
        drawYear();
    });
    on('btn-year-days-close', closeYearDays);
    on('btn-span-close', dismissSpanForm);
    on('btn-span-cancel', dismissSpanForm);
    on('span-delete', deleteSpan);
    on('span-to-task', makeOathTask);
    on('btn-categories-close', dismissCategories);
    on('btn-categories-cancel', dismissCategories);
    on('btn-category-add', () => addCategoryRow().focus());
    document.getElementById('span-form').onsubmit = submitSpanForm;
    document.getElementById('categories-form').onsubmit = submitCategories;
    spanInput('kind').onchange = updateSpanForm;
    spanInput('first').onchange = () => {
        // The last day follows the first, unless it is still after it.
        const first = spanInput('first').value;
        if (!first) spanInput('last').value = '';
        else if (spanInput('last').value < first) spanInput('last').value = first;
        updateSpanForm();
    };
    const sheet = document.getElementById('year-days-sheet');
    sheet.onclick = (e) => {
        if (e.target === sheet) closeYearDays();
    };
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && overlays.at(-1)?.name === 'year-days') closeYearDays();
    });
    setupDayPicking();
    setupYearPlan();
}
