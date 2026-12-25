// ================= PLAN THE YEAR =================
// Asks for the three things a year is built on, one step at a time: the Great Deed, the Raids and
// the Oaths. Each step is saved when it is left, so stopping half way loses nothing.
const QUARTERS = ['Jan–Mar', 'Apr–Jun', 'Jul–Sep', 'Oct–Dec'];
const PLAN_STEPS = [
    {
        kind: 'deed', title: 'The Great Deed',
        ask: year => `Your misogi: the one challenge that makes ${year} the year you remember. Pick one hard enough that you might fail.`,
        slots: [{ label: 'Great Deed', hint: 'Run a marathon' }],
    },
    {
        kind: 'raid', title: 'Raids',
        ask: () => 'Six mini-adventures, one every two months. A day or a weekend is enough, if it is something you would not normally do.',
        slots: MONTH_PAIRS.map((label, i) => ({
            label, months: i + 1,
            hint: ['Sleep in the snow', 'Hike to a summit', 'Cycle to the sea', 'Swim at night', 'Cook for ten friends', 'A city by night train'][i],
        })),
    },
    {
        kind: 'oath', title: 'Oaths',
        ask: () => 'Four habits, a new one each quarter. Keep each small enough to do on your worst day.',
        slots: QUARTERS.map((label, i) => ({
            label, quarter: i + 1,
            hint: ['Read 10 pages a day', 'Walk before breakfast', 'Call someone every Sunday', 'No phone in bed'][i],
        })),
    },
];

let planning = null; // { year, step } while the plan is open
let planRows = [];   // what is on the current step: { slot, item, name, first }

function inPlace(items, step, slot) {
    return items.filter(item => item.kind === step.kind
        && (!slot.months || item.months === slot.months) && (!slot.quarter || item.quarter === slot.quarter));
}

// How many places of a step have something in them.
function placesFilled(items, step) {
    return step.slots.filter(slot => inPlace(items, step, slot).length).length;
}

// The year the button offers to plan: in December the next one, else the one shown while it has
// empty places. `items` is null while they are unknown.
function yearToPlan(shown, today, items) {
    const current = Number(today.slice(0, 4));
    if (shown < current) return null;
    if (shown === current && today.slice(5, 7) === '12') return shown + 1;
    if (!items) return null;
    return PLAN_STEPS.some(step => placesFilled(items, step) < step.slots.length) ? shown : null;
}

const plannedItems = () => yearItems().filter(item => item.year === yearShown);

async function openYearPlan() {
    const year = yearToPlan(yearShown, getTodayISO(), plannedItems());
    if (!year) return;
    const opener = placeOf(document.activeElement); // the button hides while the year is read
    if (year !== yearShown) stepYear(year - yearShown);
    await refreshYear();
    if (state.activeView !== 'year' || yearShown !== year || planning) return;
    if (yearFailed || yearPlan?.year !== year) {
        showToast(`Could not read ${year} from the server`);
        return;
    }
    planning = { year, step: 0 };
    newForm('plan');
    drawPlanStep();
    showDialog('plan-modal', { opener });
    openOverlay('plan', dismissYearPlan);
    focusPlan();
}

function drawPlanStep() {
    const step = PLAN_STEPS[planning.step];
    const last = planning.step === PLAN_STEPS.length - 1;
    document.getElementById('plan-progress').textContent = `Plan ${planning.year}: step ${planning.step + 1} of ${PLAN_STEPS.length}`;
    document.getElementById('plan-title').textContent = step.title;
    document.getElementById('plan-ask').textContent = step.ask(planning.year);
    document.getElementById('plan-back').hidden = planning.step === 0;
    document.querySelector('#plan-form [type="submit"]').textContent = last ? 'Finish' : 'Next';
    showFormError('plan-form-error', '');
    const box = document.getElementById('plan-rows');
    box.innerHTML = '';
    const items = plannedItems();
    planRows = step.slots.flatMap(slot => {
        const there = inPlace(items, step, slot);
        return (there.length ? there : [null]).map(item => planRow(box, slot, item, step.kind === 'deed'));
    });
}

function planRow(box, slot, item, dated) {
    const field = (text, input) => {
        const label = make('label', 'plan-row');
        input.className = 'form-control';
        label.append(make('span', '', text), input);
        box.appendChild(label);
        return input;
    };
    const name = field(slot.label, make('input'));
    name.value = item?.title || '';
    // Emptying a name does not delete what is there, and the old one shows through.
    name.placeholder = item?.title || slot.hint;
    let first = null;
    if (dated) {
        first = make('input');
        first.type = 'date';
        field('First day, if you know it', first);
        first.min = `${planning.year}-01-01`;
        first.max = `${planning.year}-12-31`;
        first.value = item?.first || '';
        first.dataset.year = planning.year;
        enhanceDateField(first);
        const needName = () => { name.required = Boolean(first.value) && !item; };
        first.oninput = needName;
        first.onchange = needName;
    }
    return { slot, item, name, first, newId: newItemId() };
}

// What to send for a row, or null when there is nothing new in it.
function planChange({ slot, item, name, first, newId }) {
    const title = name.value.trim() || item?.title;
    if (!title) return null;
    const day = first ? first.value || null : item?.first ?? null;
    if (item && title === item.title && day === item.first) return null;
    const base = item || {
        id: null, new_id: newId, year: planning.year, kind: PLAN_STEPS[planning.step].kind, first: null, last: null, category: null,
        pencilled: false, months: slot.months ?? null, quarter: slot.quarter ?? null,
    };
    if (day === base.first) return { ...base, title };
    // A new first day moves the whole stretch.
    const length = base.first ? Math.round((new Date(base.last) - new Date(base.first)) / 86400000) : 0;
    const end = day && new Date(`${day}T00:00Z`);
    end?.setUTCDate(end.getUTCDate() + length);
    return { ...base, title, first: day, last: end ? end.toISOString().slice(0, 10) : null, pencilled: base.pencilled && Boolean(day) };
}

// Saves the step, then goes `by` steps on. A refusal stays on it.
async function movePlan(by) {
    if (!planning || isSaving('plan') || !document.getElementById('plan-form').reportValidity()) return;
    const changes = planRows.map(row => ({ row, body: planChange(row) })).filter(change => change.body);
    if (changes.length) {
        const stillOpen = startSaving('plan');
        let error = null;
        await finishDeletions(); // one waiting for Undo still holds its place
        for (const { row, body } of changes) {
            const result = await sendChange('/year/items', body);
            error = result.error;
            if (error) {
                error = `Could not save \u201c${body.title}\u201d: ${error}`;
                break;
            }
            row.item = result.item; // so that another try changes it, and does not add it again
            keepYearItem(result.item);
        }
        await refreshYear();
        stillOpen();
        if (error) {
            // One deleted elsewhere is added as new by the next try.
            planRows.filter(row => row.item && !yearFailed && !plannedItems().some(i => i.id === row.item.id))
                .forEach(row => { row.item = null; });
            showFormError('plan-form-error', error);
            return;
        }
    }
    planning.step += by;
    if (planning.step === PLAN_STEPS.length) {
        finishYearPlan();
        return;
    }
    drawPlanStep();
    slideIn(document.getElementById('plan-step'), by);
    focusPlan();
}

function finishYearPlan() {
    const { year } = planning;
    const items = plannedItems();
    const [deed, raids, oaths] = PLAN_STEPS.map(step => placesFilled(items, step));
    closeYearPlan();
    showToast(`${year}: ${deed ? 'Great Deed named' : 'no Great Deed yet'}, ${raids} of 6 Raids, ${oaths} of 4 Oaths`);
}

// On a phone the keyboard would cover the question before it is read.
function focusPlan() {
    if (isPhone()) document.getElementById('plan-title').focus();
    else (planRows.find(row => !row.name.value) || planRows[0]).name.focus();
}

function closeYearPlan() {
    hideDialog('plan-modal');
    planning = null;
    closeOverlay('plan');
}

function dismissYearPlan() {
    dismiss('plan', () => planRows.some(row => planChange(row) || (!row.item && row.first?.value)), closeYearPlan);
}

function setupYearPlan() {
    document.getElementById('year-plan-next').onclick = openYearPlan;
    document.getElementById('btn-plan-close').onclick = dismissYearPlan;
    document.getElementById('plan-back').onclick = () => movePlan(-1);
    const form = document.getElementById('plan-form');
    form.onsubmit = (e) => {
        e.preventDefault();
        movePlan(1);
    };
    form.addEventListener('keydown', (e) => {
        if (e.key !== 'Enter' || e.isComposing || e.target.tagName !== 'INPUT') return;
        const inputs = [...form.querySelectorAll('input')];
        const next = inputs[inputs.indexOf(e.target) + 1];
        if (!next) return; // the last one submits
        e.preventDefault();
        next.focus();
    });
}
