// Search, and the rows of archived tasks it shares with Archive.
// Shares the globals of app.js and the other scripts.

function searchForm(text) {
    return text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\u03c2/g, '\u03c3');
}

// What a search finds, here and in the archive. A label is also found with its "#".
function matchesSearch(task, text) {
    const wanted = searchForm(text.trim());
    return [task.title, task.project, ...(task.labels || []).map(label => `#${label}`), ...task.comments || []]
        .some(field => field && searchForm(field).includes(wanted));
}

// Drawing many more rows would hold up the typing.
const SEARCH_ROWS = 100;

function searchCount(found, word) {
    const more = found - SEARCH_ROWS;
    return countOf(found, word) + (more > 0 ? `, ${more} more not shown` : '');
}

// The archive as last asked for: null until it has come.
let searchArchive = null;
let searchArchiveFailed = false;
const searchArchiveRows = new Map();

async function openSearch() {
    await switchView('search');
    document.getElementById('search-input').focus();
}

function renderSearch() {
    const text = document.getElementById('search-input').value.trim();
    const found = text ? sortTasks(state.tasks.filter(t => !t.completed && matchesSearch(t, text))) : [];
    document.getElementById('search-results').replaceChildren(...found.slice(0, SEARCH_ROWS).map(t => taskRow(t)));
    let status = '';
    if (text && state.offline && !state.tasks.length) status = 'Not connected';
    else if (text) status = found.length ? searchCount(found.length, 'open task') : 'No open tasks match';
    document.getElementById('search-status').textContent = status;
    drawSearchArchive();
}

async function refreshSearchArchive() {
    if (!document.getElementById('search-archived').checked) return;
    try {
        const res = await read('/archive');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        searchArchive = await res.json();
        searchArchiveFailed = false;
    } catch (err) {
        console.error("Error loading archived tasks:", err);
        searchArchiveFailed = true;
    }
    drawSearchArchive();
}

function drawSearchArchive() {
    const text = document.getElementById('search-input').value.trim();
    const section = document.getElementById('search-archive');
    section.hidden = !text || !document.getElementById('search-archived').checked;
    if (section.hidden) return;
    const found = (searchArchive || []).filter(t => matchesSearch(t, text));
    const shown = found.slice(0, SEARCH_ROWS);
    drawArchiveRows(document.getElementById('search-archive-results'), shown,
        searchArchiveRows, archiveRowKeys(shown, searchArchiveRows));
    let status = found.length ? searchCount(found.length, 'archived task') : 'No archived tasks match';
    if (searchArchiveFailed) status = 'Could not load the archive';
    else if (!searchArchive) status = 'Loading the archive\u2026';
    document.getElementById('search-archive-status').textContent = status;
}

function setupSearch() {
    document.getElementById('search-input').oninput = renderSearch;
    document.getElementById('search-archived').onchange = () => {
        drawSearchArchive();
        refreshSearchArchive();
    };
}

// ----------------- HISTORY AND ARCHIVE RENDERER -----------------
// The rows of the archive by what they show, so that a redraw keeps the ones still right.
const archiveRows = new Map();

// Outside renderAnalytics, so a kept row does not keep its whole render in memory.
function bindUnarchive(item, project, id) {
    onClickOnly(item.querySelector('.task-actions button'), () => triggerUnarchiveTask(project, id));
}

// A row shows its task, and its date in words that can change with the day. Rows kept in
// `kept` that no longer read so are dropped.
function archiveRowKeys(tasks, kept) {
    const rowKeys = new Map(tasks.map(t => [t, JSON.stringify([formatDateFriendly(t.completion_date), t])]));
    const current = new Set(rowKeys.values());
    kept.forEach((row, key) => current.has(key) || kept.delete(key));
    return rowKeys;
}

function archiveRow(task) {
    const item = document.createElement('div');
    item.className = 'task-item completed';
    item.style.opacity = '0.75';
    
    // Build task tags list
    let tagsHtml = '';
    if (task.labels && task.labels.length > 0) {
        task.labels.forEach(l => {
            tagsHtml += `
                <span class="task-tag">
                    <i class="fa-solid fa-tag"></i> ${escapeHtml(l)}
                </span>
            `;
        });
    }
    // Project tag
    tagsHtml += `
        <span class="task-tag project-tag">
            <i class="fa-solid fa-folder-open"></i> ${escapeHtml(task.project)}
        </span>
    `;
    // Section tag if exists
    if (task.section && task.section !== 'Default' && task.section !== 'Tasks') {
        tagsHtml += `
            <span class="task-tag">
                <i class="fa-solid fa-circle-nodes"></i> ${escapeHtml(task.section)}
            </span>
        `;
    }
    
    tagsHtml += durationTag(task);
    
    // Completion Date Tag
    if (task.completion_date) {
        tagsHtml += `
            <span class="task-tag date-tag">
                <i class="fa-regular fa-calendar-check"></i> Archived: ${escapeHtml(formatDateFriendly(task.completion_date))}
            </span>
        `;
    }
    
    // Build comments list if any
    let commentsHtml = '';
    if (task.comments && task.comments.length > 0) {
        commentsHtml = `
            <div class="task-comments-list">
                ${task.comments.map(c => `<div class="task-comment-item">• ${escapeHtml(c)}</div>`).join('')}
            </div>
        `;
    }
    
    item.innerHTML = `
        <div class="task-checkbox-container">
            <button class="task-checkbox" aria-label="Completed" style="cursor:default;">
                <i class="fa-solid fa-check" style="opacity:1; transform:scale(1);"></i>
            </button>
        </div>
        <div class="task-details" style="cursor:default; flex-grow:1;">
            <div class="task-title" style="text-decoration:line-through; color:var(--text-muted);">${escapeHtml(task.title)}</div>
            <div class="task-meta" style="margin-top:6px; display:flex; flex-wrap:wrap; gap:6px;">
                ${tagsHtml}
            </div>
            ${commentsHtml}
        </div>
        <div class="task-actions" style="margin-left:12px; display:flex; gap:8px;">
            <button class="btn-icon" title="Unarchive Task" aria-label="Unarchive ${escapeHtml(task.title)}">
                <i class="fa-solid fa-rotate-left"></i>
            </button>
        </div>
    `;
    
    bindUnarchive(item, task.project, task.id);
    return item;
}

// Rows that stay are not moved: that would lose the focus and the place in the list.
function drawArchiveRows(listEl, tasks, kept, rowKeys) {
    const rows = tasks.map(task => {
        const key = rowKeys.get(task);
        if (!kept.has(key)) kept.set(key, archiveRow(task));
        return kept.get(key);
    });
    const staying = new Set(rows);
    [...listEl.childNodes].forEach(node => staying.has(node) || node.remove());
    let next = listEl.firstChild;
    rows.forEach(row => {
        if (row === next) next = row.nextSibling;
        else listEl.insertBefore(row, next);
    });
}
