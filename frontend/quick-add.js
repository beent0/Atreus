// Reads a typed line as a task: dates, project, labels, priority and duration.
// Shares the globals of app.js and the other scripts.

// ================= NATURAL LANGUAGE PARSER =================
// The label field's text as labels that can be written as #tags.
function normalizeLabels(raw) {
    const labels = raw.split(/,|\s+(?=#)/)
        .map(l => l.trim().replace(/^#+/, '').trim().replace(/[\s-]*\s[\s-]*/g, '-'))
        .filter(l => l && !/^\p{N}+$/u.test(l));
    return [...new Set(labels)];
}

// Quick add reads whole words only: whitespace or the start before, and after
// them only punctuation up to whitespace or the end.
function quickAddWord(pattern, flags = 'iu') {
    return new RegExp(`(?<!\\S)(?:${pattern})(?=[.,;:!?)]*(?!\\S))`, flags);
}

// Balanced quoted text. The opening quote follows a space, `(` or the start, so
// an inch mark (2") does not open one.
const QUOTED_TEXT = /(?<![^\s(])(?:"[^"]*"|“[^“”]*”|„[^„“”]*[“”]|«[^«»]*»)/gu;

// Drops the backslash that kept a word as typed, when a new task is saved. Other
// backslashes stay: only one before something quick add would read is an escape.
function unescapeQuickAdd(title, project = null) {
    const quoted = [];
    const bare = word => word.replace(/[,;:]+$/, ''); // a comma goes with what follows it
    return title
        .replace(QUOTED_TEXT, (match) => `\u0000${quoted.push(match) - 1}\u0000`)
        .replace(/(?<!\S)\\(?=(.*))/gsu, (backslash, rest) => {
            const words = rest.split(/\s+/);
            // A shortcut spans at most three words ("in 3 days").
            const read = [1, 2, 3].some((count) => {
                const parsed = parseNaturalLanguageTask(words.slice(0, count).join(' '), new Set(), project);
                return bare(parsed.title.split(' ')[0]) !== bare(words[0]);
            });
            return read ? '' : backslash;
        })
        .replace(/\u0000(\d+)\u0000/g, (_, i) => quoted[i]);
}

// The project a # word names: its whole name, or a last part no other project shares.
// Spaces in a name are typed as hyphens.
function projectNamed(word) {
    const typed = word.toLowerCase();
    const names = state.projects.map(p => p.name);
    const spelt = name => name.toLowerCase().replace(/\s+/g, '-');
    const whole = names.find(name => spelt(name) === typed);
    if (whole) return whole;
    const ending = names.filter(name => spelt(name).split('/').pop() === typed);
    return ending.length === 1 ? ending[0] : null;
}

// The section of `project` that `word` names, spaces written as hyphens. Inbox shows none.
function sectionNamed(project, word) {
    if (!project || project === 'Inbox') return null;
    const sections = hideDeletedSections(project, state.projects.find(p => p.name === project)?.sections || []);
    return sections.find(name => name.toLowerCase().replace(/\s+/g, '-') === word.toLowerCase()) || null;
}

// Marks where quick add took words out, one for each character, so that what is left keeps its
// place in the title. It counts as a space, and tidyTitle removes it.
const TAKEN = '\u2028';

// The title with the gaps closed, and without the punctuation that joined only what was taken out.
function tidyTitle(title) {
    return title
        .replace(/\u2028+/g, TAKEN)
        .replace(/^(?: *\u2028[.,;:!?)]*)+(?!\S)/, '')
        .replace(/[,;:\s]*\u2028[,;:]*[^\S\u2028]*$/, '')
        .replace(/[,;:]*\s*\u2028(?=[.,;:!?)])/g, '')
        .replace(/\s+/g, ' ').trim();
}

// The first /word of `title` that names a section of `project`, and the title without it.
// `found` is told where the word is.
function takeSection(title, project, found = () => {}) {
    let section = null;
    title = title.replace(/(^|\s)\/(\S+)/g, (match, before, word, at) => {
        if (section) return match;
        // The whole word first, as a section's name may itself end in punctuation
        let name = word;
        while (!(section = sectionNamed(project, name)) && /[.,;:!?)]$/.test(name)) name = name.slice(0, -1);
        if (!section) return match;
        found(at + before.length, name.length + 1);
        return before + TAKEN.repeat(name.length + 1) + word.slice(name.length);
    });
    return { title, section };
}

const WEEKDAY_NAMES = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];

const MONTH = '(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?'
    + '|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)';
const DAY = '(0?[1-9]|[12]\\d|3[01])';
// Only a year of this century, so an amount after the day is not one
const YEAR = '(?:,?\\s+(20\\d{2}))?';
// Either order in one pattern: where two dates overlap, the one that starts first is read.
const MONTH_DATE = `(${MONTH})\\s+${DAY}(?:st|nd|rd|th)?${YEAR}|${DAY}(st|nd|rd|th)?\\s+(${MONTH})${YEAR}`;

// A month and a day with no year is the next such date, today included. No such day, no date.
function monthDate(month, day, year) {
    const index = 'jan feb mar apr may jun jul aug sep oct nov dec'.split(' ').indexOf(month.slice(0, 3).toLowerCase());
    const on = (y) => {
        const iso = `${y}-${String(index + 1).padStart(2, '0')}-${day.padStart(2, '0')}`;
        return toLocalISO(new Date(`${iso}T00:00`)) === iso ? iso : null;
    };
    if (year) return on(year);
    // Up to eight years on, for 29 February
    const now = new Date().getFullYear();
    for (let y = now; y <= now + 8; y++) {
        const date = on(y);
        if (date && date >= getTodayISO()) return date;
    }
    return null;
}

// The date a MONTH_DATE match means. "2 may" before a word is the verb, unless written 2nd or May.
function monthDateOf(match) {
    const [whole, month, day, year, dayFirst, ordinal, monthAfter, yearAfter] = match;
    if (month) return monthDate(month, day, year);
    const verb = monthAfter === 'may' && !ordinal && !yearAfter
        && /^\s+\p{L}/u.test(match.input.slice(match.index + whole.length));
    return verb ? null : monthDate(monthAfter, dayFirst, yearAfter);
}

// The ways a day can be typed, each with the date it means; the first that matches wins.
const DATE_WORDS = [
    ['(?:on\\s+)?(\\d{4}-\\d{2}-\\d{2})', ([, iso]) => toLocalISO(new Date(`${iso}T00:00`)) === iso ? iso : null],
    ['today', () => getTodayISO()],
    ['tomorrow', () => getTomorrowISO()],
    ['in\\s+(\\d+)\\s+(day|week)s?', ([, n, unit]) => addDaysISO(n * (unit.toLowerCase() === 'week' ? 7 : 1))],
    ['next\\s+week', () => getNextWeekISO()],
    // After the relative days ("today for Jan 5 party") and before a weekday ("monday march 30")
    [`(?:on\\s+)?(?:${MONTH_DATE})`, monthDateOf],
    // The next occurrence, never today; Sunday is looked for last
    ...[1, 2, 3, 4, 5, 6, 0].map(day => [`(?:(?:next|on)\\s+)?${WEEKDAY_NAMES[day]}`,
        () => addDaysISO((day - new Date().getDay() + 7) % 7 || 7)]),
];

// The date `text` names as a whole, or null.
function dateNamed(text) {
    for (const [pattern, dateOf] of DATE_WORDS) {
        const match = text.match(new RegExp(`^(?:${pattern})$`, 'i'));
        if (match) return dateOf(match);
    }
    return null;
}

// A length of time: 30m, 2h, 1h30m, 1.5 hours. A single letter takes no space, as "5 m" is metres.
const HOURS = '(\\d+(?:\\.\\d+)?)(?:h|\\s*(?:hrs?|hours?))';
const MINUTES = '(\\d+)(?:m|\\s*(?:mins?|minutes?))';
const DURATION = new RegExp(`^(?=\\d)(?:${HOURS})?\\s*(?:${MINUTES})?$`, 'i');
// Quick add reads one only after "~", in lowercase, so "for 500m" and "~2M" stay text.
const QUICK_DURATION = '~(\\d+(?:\\.\\d+)?h(?:\\d+m)?|\\d+m)';

// The minutes a written length is, or 0 when Atreus cannot tell.
function durationMinutes(text) {
    const [, hours = 0, minutes = 0] = (text || '').trim().match(DURATION) || [];
    return Math.round(Number(hours) * 60 + Number(minutes));
}

function formatDuration(minutes) {
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    return `${hours ? `${hours}h` : ''}${rest || !hours ? `${rest}m` : ''}`;
}

// What the tasks' estimates add up to, or '' when none has one.
function totalDuration(tasks) {
    const minutes = tasks.reduce((sum, task) => sum + durationMinutes(task.duration), 0);
    return minutes ? formatDuration(minutes) : '';
}

// `keep` names the fields not to read: their words stay in the title. `words`, when given, is
// filled with where each word that was read stands in `text`, and its kind (quickAddWords).
// `plain` holds the places, `{start, end}`, of words to leave as text.
function parseNaturalLanguageTask(text, keep = new Set(), chosen = null, words = [], plain = []) {
    let title = text;
    let priority = null;
    let due_date = null;
    let due_time = null;
    let is_deadline = false;
    let labels = [];
    let recurring = null;

    // Hidden text is put back untouched at the end. Like what is taken, it keeps its length.
    const hidden = [];
    const quotes = [...text.matchAll(QUOTED_TEXT)].map(match => ({ start: match.index, end: match.index + match[0].length }));
    let after = 0;
    for (const { start, end } of [...quotes, ...plain].sort((a, b) => a.start - b.start)) {
        if (start < after) continue; // inside the quotes before it
        // Two with nothing between them are one gap, and come back as one
        if (hidden.length && start === after) hidden.push(hidden.pop() + text.slice(start, end));
        else hidden.push(text.slice(start, end));
        title = title.slice(0, start) + '\u0000'.repeat(end - start) + title.slice(end);
        after = end;
    }

    // Around what was taken before, as in "next p1 week", there are two words to show
    const found = (kind, at, length) => {
        for (const part of title.slice(at, at + length).matchAll(/[^\s\u2028](?:[^\u2028]*[^\s\u2028])?/g)) {
            words.push({ kind, start: at + part.index, end: at + part.index + part[0].length });
        }
    };
    const cut = (match, kind) => {
        found(kind, match.index, match[0].length);
        title = title.slice(0, match.index) + TAKEN.repeat(match[0].length) + title.slice(match.index + match[0].length);
    };
    const take = (pattern, kind) => {
        const match = title.match(quickAddWord(pattern));
        if (match) cut(match, kind);
        return match;
    };

    // 1. Extract the project (#name) and labels (@word). A # word that names no project is a
    // label too, as that is how the file reads it. A word that is not wholly a tag stays.
    let project = null;
    title = title.replace(/(^|\s)([#@])(\S+)/gu, (match, before, mark, word, at) => {
        const tag = word.replace(/[.,;:!?)]+$/, '');
        const taken = (kind) => {
            found(kind, at + before.length, tag.length + 1);
            return before + TAKEN.repeat(tag.length + 1) + word.slice(tag.length);
        };
        const named = mark === '#' && !/^\p{N}+$/u.test(tag) && projectNamed(tag);
        if (named) {
            if (project || keep.has('project')) return match;
            project = named;
            return taken('project');
        }
        if (!/^[\p{L}\p{M}\p{N}_\/-]+$/u.test(tag) || /^\p{N}+$/u.test(tag)) return match;
        labels.push(tag);
        return taken('label');
    });

    // /Name is a section of the project typed, or already chosen
    let section = null;
    if (!keep.has('section')) {
        ({ title, section } = takeSection(title, project || chosen, (at, length) => found('project', at, length)));
    }

    // 2. A date in braces is the hard deadline, as in Todoist: {friday}, {2026-12-25}
    let deadline_date = null;
    if (!keep.has('is_deadline') && !keep.has('deadline_date')) {
        title = title.replace(/(?<!\S)\{([^{}]*)\}(?=[.,;:!?)]*(?!\S))/g, (match, inside, at) => {
            const date = !deadline_date && dateNamed(inside.trim());
            if (!date) return match;
            deadline_date = date;
            is_deadline = true;
            found('deadline', at, match.length);
            return TAKEN.repeat(match.length);
        });
    }

    // 3. Extract 12h & 24h Time formats (e.g. 2:30pm, 9am, at 14:30, 14h30)
    if (!keep.has('due_time') && !due_time) {
        const time12 = take('(?:at\\s+)?(1[0-2]|0?[1-9])(?::([0-5]\\d))?\\s*(am|pm)', 'date');
        if (time12) {
            const hh = Number(time12[1]) % 12 + (time12[3].toLowerCase() === 'pm' ? 12 : 0);
            due_time = `${String(hh).padStart(2, '0')}:${time12[2] || '00'}`;
        } else {
            const time24 = take('(?:at\\s+)?([01]?\\d|2[0-3])[:h]([0-5]\\d)', 'date');
            if (time24) due_time = `${time24[1].padStart(2, '0')}:${time24[2]}`;
        }
    }

    // 4. Extract Priorities (p1, p2, p3, p4)
    const prioMatch = !keep.has('priority') && take('p([1-4])', 'priority');
    if (prioMatch) priority = Number(prioMatch[1]);

    // 5. Extract Recurring (every monday, every day, etc.)
    const recurMatch = !keep.has('recurring')
        && take('every\\s+(?:day|week|month|monday|tuesday|wednesday|thursday|friday|saturday|sunday)', 'repeat');
    if (recurMatch) recurring = recurMatch[0].toLowerCase().replace(/\s+/g, ' '); // "every p1 week"

    // 6. Extract Due Dates (2026-12-20, today, tomorrow, in X days, monday, etc.)
    if (!keep.has('due_date')) {
        for (const [pattern, dateOf] of DATE_WORDS) {
            const match = [...title.matchAll(quickAddWord(pattern, 'giu'))].find(dateOf);
            if (!match) continue;
            cut(match, 'date');
            due_date = dateOf(match);
            break;
        }
    }

    // 7. A time estimate (~30m)
    let duration = null;
    const lasting = !keep.has('duration') && title.match(quickAddWord(QUICK_DURATION, 'u'));
    const minutes = lasting ? durationMinutes(lasting[1]) : 0;
    if (minutes && minutes <= 24 * 60) {
        cut(lasting, 'duration');
        duration = formatDuration(minutes);
    }

    return {
        title: tidyTitle(title).replace(/\u0000+/g, (gap) => hidden.shift() ?? gap).replace(/\s+/g, ' '),
        priority,
        due_date,
        due_time,
        is_deadline,
        deadline_date,
        recurring,
        labels,
        ...(section && { section }),
        ...(duration && { duration }),
        ...(project && { project }),
    };
}

// The words of a title that quick add reads, in order, for the form to colour while typing:
// where each starts and ends, and its kind. A priority's has the number in it, as `priority-1`.
function quickAddWords(title, keep = new Set(), project = null, plain = []) {
    const words = [];
    const { priority } = parseNaturalLanguageTask(title, keep, project, words, plain);
    return words
        .map(word => word.kind === 'priority' ? { ...word, kind: `priority-${priority}` } : word)
        .sort((a, b) => a.start - b.start);
}

// Where the `plain` words of `before` are in `after`, the same title after one edit. One that was
// edited itself, or joined to other letters, is a new word, and is read again.
function movePlainWords(plain, before, after) {
    const most = Math.min(before.length, after.length);
    let same = 0; // at the start
    while (same < most && before[same] === after[same]) same++;
    let tail = 0; // at the end
    while (tail < most - same && before.at(-1 - tail) === after.at(-1 - tail)) tail++;
    const by = after.length - before.length;
    const letter = /[\p{L}\p{N}]/u;
    return plain.flatMap(({ start, end }) => end <= same ? { start, end }
        : start >= before.length - tail ? { start: start + by, end: end + by } : [])
        .filter(({ start, end }) => !letter.test(after[start - 1] ?? '') && !letter.test(after[end] ?? ''));
}

// `tidyTitle`, and where the `plain` words are in what it gives back.
function tidyAround(title, plain) {
    const marks = plain.map((_, i) => String.fromCharCode(0xE000 + i));
    let tidy = tidyTitle(plain.reduce((left, { start, end }, i) =>
        left.slice(0, start) + marks[i].repeat(end - start) + left.slice(end), title));
    const words = plain.map(({ start, end }, i) => {
        const at = tidy.indexOf(marks[i]);
        return { start: at, end: at + end - start };
    });
    words.forEach((word, i) => {
        tidy = tidy.slice(0, word.start) + title.slice(plain[i].start, plain[i].end) + tidy.slice(word.end);
    });
    return { title: tidy, words };
}

// Whether a title has more than spaces and punctuation left once its shortcuts are read.
const hasWords = (title) => /[^\s.,;:!?)]/.test(title);

// The add form's values with the title's shortcuts read into them, or null when
// nothing would be left of the title. Only what the text names is overwritten.
function applyQuickAdd(form, keep = new Set(), plain = []) {
    const parsed = parseNaturalLanguageTask(form.title, keep, form.project, [], plain);
    if (!hasWords(parsed.title)) return null;
    const result = { ...form, title: parsed.title };
    for (const field of ['priority', 'due_date', 'due_time', 'is_deadline', 'deadline_date', 'recurring', 'duration', 'project', 'section']) {
        if (parsed[field]) result[field] = parsed[field];
    }
    // A section is its project's, and does not go along to another
    if (parsed.project && parsed.project !== form.project && !parsed.section && form.section) result.section = 'Default';
    if (parsed.labels.length) {
        result.labels = normalizeLabels([form.labels, ...parsed.labels].join(', ')).join(', ');
    }
    // A time is only saved beside a date, so a typed time on its own means today.
    if (parsed.due_time && !result.due_date && !result.is_deadline && !keep.has('due_date')) {
        result.due_date = getTodayISO();
    }
    return result;
}

// What quick add would read from the title, as the lines shown under the field.
function quickAddPreview(form, keep = new Set(), plain = []) {
    const result = applyQuickAdd(form, keep, plain);
    if (!result) return [];
    const parsed = parseNaturalLanguageTask(form.title, keep, form.project, [], plain);
    const day = (iso) => formatDateLong(iso) + (iso.slice(0, 4) === getTodayISO().slice(0, 4) ? '' : ` ${iso.slice(0, 4)}`);
    const date = parsed.due_date || (result.due_date !== form.due_date && result.due_date);
    return [
        date && day(date),
        parsed.due_time,
        parsed.is_deadline && `Deadline ${day(parsed.deadline_date)}`,
        parsed.priority && `Priority ${parsed.priority}`,
        parsed.recurring,
        parsed.duration,
        parsed.project && `#${parsed.project}`,
        parsed.section && `/${parsed.section}`,
        ...parsed.labels.map(label => `@${label}`),
    ].filter(Boolean);
}
