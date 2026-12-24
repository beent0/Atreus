// ================= TASK LINES FROM AN OLDER VERSION =================
// Shows what the server could not do with them as it started (backend/upgrade.py), and asks
// what only the user knows. An older server has no such route, and then nothing is shown.
const DISMISSED_KEY = 'atreus_upgrade_notices_dismissed';

async function loadOlderLines() {
    try {
        const res = await fetch(`${API_BASE}/older-lines`);
        if (res.ok) renderOlderLines(await res.json());
    } catch (err) {
        console.error("Error fetching older lines:", err);
    }
}

function renderOlderLines({ blocked, notices, lines, count }) {
    const box = document.getElementById('older-lines');
    const list = items => `<ul>${items.map(item => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`;
    const button = (id, text, kind) => `<button type="button" class="btn ${kind}" id="${id}">${text}</button>`;
    const seen = JSON.stringify(notices);
    let html = '';
    if (blocked) {
        html = `<strong>Atreus is read-only.</strong> Your tasks were written by an older version, and their dates and
            priorities could not be converted. The vault gave this error: ${escapeHtml(blocked)}. Until it is solved they show
            as emoji in the titles. Nothing was lost.<br>${button('older-lines-retry', 'Try again', 'btn-primary')}`;
    } else if (count) {
        html = `<strong>An older version of Atreus changed this vault.</strong> It read emoji such as 📅 and ⭐ as dates and
            priorities; this version reads them as text. Which are these ${count} task ${count === 1 ? 'line' : 'lines'}?
            ${list(count > lines.length ? [...lines, `and ${count - lines.length} more`] : lines)}
            ${button('older-lines-convert', 'Dates and priorities', 'btn-primary')}
            ${button('older-lines-keep', 'Text in the title', 'btn-secondary')}`;
    } else if (notices.length && localStorage.getItem(DISMISSED_KEY) !== seen) {
        html = `<strong>After the update:</strong>${list(notices)}
            ${button('older-lines-dismiss', 'Dismiss', 'btn-secondary')}`;
    }
    box.innerHTML = html;
    box.hidden = !html;

    const on = (id, act) => {
        const el = document.getElementById(id);
        if (el) el.onclick = act;
    };
    const answer = convert => async event => {
        event.target.disabled = true;
        const result = await sendChange('/older-lines', { convert });
        if (result.error) {
            event.target.disabled = false;
            reportChanges('', `Could not convert the lines: ${result.error}`);
            return;
        }
        renderOlderLines(result);
        await syncAllData();
    };
    on('older-lines-retry', answer(true));
    on('older-lines-convert', answer(true));
    on('older-lines-keep', answer(false));
    on('older-lines-dismiss', () => {
        localStorage.setItem(DISMISSED_KEY, seen);
        box.hidden = true;
    });
}

document.addEventListener('DOMContentLoaded', loadOlderLines);
