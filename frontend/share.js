// What another app shared, until the add form takes it.
// Shares the globals of app.js and the other scripts.

// ================= SHARED FROM ANOTHER APP =================
// What waits for the add form, oldest first, over a reload too. It leaves when saved or cancelled.
const SHARE_KEY = 'atreus_shared';
const SHARE_LINKS_KEY = 'atreus_share_links'; // when the Android app's last ones were shared
const SHARE_FIELDS = ['title', 'text', 'url'];
const SHARE_LENGTH = 500;       // of the words in a title
const SHARE_KEPT_LENGTH = 20000; // of a longer text, kept as a comment
const SHARE_WAITING = 10;
const SHARE_LINK = /\bhttps?:\/\/\S+/g;
let shownShare = false; // the add form holds the oldest one
let shareNote = '';     // its comment

// The words up to `length`, with no link cut in two
function cutWords(words, length) {
    if (words.length <= length) return words;
    const split = [...words.matchAll(SHARE_LINK)].find(m => m.index < length && m.index + m[0].length > length);
    return words.slice(0, split ? split.index : length).trim();
}

// A new task for what was shared: a title of one line, each part once and its link whole, and
// the full text as a comment where the title could not hold it
function sharedTask({ title, text, url }) {
    const [name, body, link] = [title, text, url].map(v => (v || '').replace(/\s+/g, ' ').trim());
    let words = body.includes(name) ? body : name.includes(body) ? name : `${name} ${body}`;
    if (!words.includes(link)) words = `${words} ${link}`.trim(); // Android sends it as the text
    if (words.length <= SHARE_LENGTH) return { title: words, note: '', cut: false };
    let note = cutWords(words, SHARE_KEPT_LENGTH);
    const cut = note !== words;
    // Links past what is kept are kept all the same
    for (const found of words.match(SHARE_LINK) || []) {
        if (!note.includes(found) && note.length + found.length <= 2 * SHARE_KEPT_LENGTH) note += ` ${found}`;
    }
    const head = cutWords(words, SHARE_LENGTH);
    const first = link || (words.match(SHARE_LINK) || [''])[0];
    const rest = head.includes(first) || first.length > SHARE_KEPT_LENGTH ? '' : first;
    return { title: [head && `${head}…`, rest].filter(Boolean).join(' '), note, cut };
}

// An invisible word joiner keeps another app's words from being read back from the task line as a
// label, a field, an emoji date or an ID (#325). It shows as written, also in Obsidian.
function literalTitle(title) {
    return title.replace(/\S+/g, (word) => {
        const marked = word
            .replace(/^(?=[#^].)/, '\u2060')
            .replace(/\[(completion|due|section|repeated|deadline|priority|repeat|duration|spent)::/g, '[$1\u2060::');
        // A link stays whole
        return word.includes('://') ? marked : marked.replace(/[✅📅⏰🚨🔺⭐🔵🔁]/gu, '\u2060$&');
    });
}

function waitingShares() {
    return JSON.parse(sessionStorage.getItem(SHARE_KEY) || '[]');
}

function storeShares(shares) {
    if (shares.length) sessionStorage.setItem(SHARE_KEY, JSON.stringify(shares));
    else sessionStorage.removeItem(SHARE_KEY);
}

function takeShare(params) {
    const { title, note, cut } = sharedTask(Object.fromEntries(SHARE_FIELDS.map(f => [f, params.get(f)])));
    if (!title) return;
    const waiting = waitingShares();
    const lost = 'What you shared could not be kept';
    if (waiting.length >= SHARE_WAITING) return showToast(`Too many shares are waiting. ${lost}.`);
    try {
        storeShares([...waiting, { title, note }]);
    } catch (err) {
        console.error('Share not stored:', err.name);
        return showToast(`${lost}: the phone has no room for it.`);
    }
    if (cut) showToast('The shared text was too long: its end was cut off');
    else if (note) showToast('The full text is kept as a comment');
    openShare();
}

// The installed web app is opened with ?title=&text=&url= (manifest.json)
function takeSharedAddress() {
    const params = new URLSearchParams(location.search);
    if (!SHARE_FIELDS.some(f => params.has(f))) return openShare(); // one from before a reload
    const others = new URLSearchParams(location.search);
    SHARE_FIELDS.forEach(f => others.delete(f));
    const query = others.toString();
    history.replaceState(history.state, '', `${location.pathname}${query && `?${query}`}${location.hash}`);
    takeShare(params);
}

// atreus://shared?…, made by the Android app's MainActivity
function takeShareLink(url) {
    if (!url?.startsWith('atreus://shared?')) return;
    const params = new URL(url).searchParams;
    // Android gives the launch link again after every reload, newer shares or not.
    // Only the time is remembered: what was shared is not kept
    const taken = JSON.parse(localStorage.getItem(SHARE_LINKS_KEY) || '[]');
    if (taken.includes(params.get('at'))) return;
    localStorage.setItem(SHARE_LINKS_KEY, JSON.stringify([...taken, params.get('at')].slice(-20)));
    takeShare(params);
}

// Fills the add form, for the user to save. Never under or over a dialog, or one on its way:
// each one that closes asks again (focus.js).
async function openShare() {
    if (shownShare || openDialogs.length || !document.getElementById('sign-in').hidden) return;
    const [next] = waitingShares();
    if (!next) return;
    shownShare = true;
    await openAddTaskModal(null, 'Inbox');
    document.getElementById('task-input-due').value = '';
    taskFormAsOpened = taskFormValues(); // so that closing asks before the share is lost
    document.getElementById('task-input-title').value = next.title;
    setQuickAdd(false); // another app's words are not commands
    shareNote = next.note;
}
