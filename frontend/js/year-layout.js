// ================= LAYOUT OF THE YEAR =================
// The names, dates and lanes that year.js and plan-year.js share. It uses neither the page nor any
// other file, so it is loaded before both.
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
