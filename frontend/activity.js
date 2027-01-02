// The numbers and the log of Analytics.
// Shares the globals of app.js and the other scripts.

let archiveRead = null; // the archive as it was last read

async function renderAnalytics() {
    try {
        const res = await fetch(`${API_BASE}/archive`);
        if (!res.ok) throw new Error(`archive: HTTP ${res.status}`);
        archiveRead = await res.json();
    } catch (err) {
        console.error("Error loading archived tasks:", err);
    }
    const archivedTasks = archiveRead || [];
    
    // Set stat counters. Not read is not the same as none.
    document.getElementById('archive-total-count').textContent = archiveRead ? archivedTasks.length : '–';
    
    // Populate project filter dropdown
    const filterSelect = document.getElementById('archive-project-filter');
    const prevFilter = filterSelect ? filterSelect.value : 'all';
    const uniqueProjects = [...new Set(archivedTasks.map(t => t.project).filter(Boolean))].sort();
    // Rebuilding the menu would close it, so only for another list of projects.
    const listed = filterSelect && [...filterSelect.options].slice(1).map(o => o.value);
    if (filterSelect && JSON.stringify(listed) !== JSON.stringify(uniqueProjects)) {
        filterSelect.innerHTML = '<option value="all">All Projects</option>';
        
        uniqueProjects.forEach(proj => {
            const opt = document.createElement('option');
            opt.value = proj;
            opt.textContent = proj;
            if (proj === prevFilter) opt.selected = true;
            filterSelect.appendChild(opt);
        });
    }
    
    // A row shows its task, and its date in words that can change with the day.
    const rowKeys = archiveRowKeys(archivedTasks, archiveRows);
    
    // Filter and render task list
    const renderFilteredArchive = () => {
        const searchInput = document.getElementById('archive-search-input');
        const searchText = searchInput ? searchInput.value.trim().toLowerCase() : '';
        const projFilter = filterSelect ? filterSelect.value : 'all';
        const listEl = document.getElementById('archive-tasks-content');
        if (!listEl) return;
        
        let filtered = archivedTasks;
        if (projFilter !== 'all') {
            filtered = filtered.filter(t => t.project === projFilter);
        }
        if (searchText) {
            filtered = filtered.filter(t => matchesSearch(t, searchText));
        }
        
        if (filtered.length === 0) {
            listEl.innerHTML = `
                <div style="text-align:center; padding:30px; color:var(--text-muted); font-style:italic;">
                    <i class="fa-solid fa-folder-open" style="font-size:30px; margin-bottom:8px; display:block; opacity:0.5;"></i>
                    ${archiveRead ? 'No archived tasks found.' : 'The archive could not be read.'}
                </div>
            `;
            return;
        }
        
        drawArchiveRows(listEl, filtered, archiveRows, rowKeys);
    };
    
    // Attach change/input listeners
    const searchInput = document.getElementById('archive-search-input');
    if (searchInput) searchInput.oninput = renderFilteredArchive;
    if (filterSelect) filterSelect.onchange = renderFilteredArchive;
    
    // Initial Render
    renderFilteredArchive();
    
    // 5. Fetch Activity Logs
    fetchActivityLogs();
    renderDeleted();
}

// ----------------- What was deleted (backend/deleted.py) -----------------

let drawnDeleted = '';

// The card is there while something can be brought back. A server too old for it has none.
async function renderDeleted() {
    const card = document.getElementById('deleted-card');
    let entries = [];
    try {
        const res = await read('/deleted');
        if (res.ok) entries = await res.json();
        else if (res.status !== 404) throw new Error(`deleted: HTTP ${res.status}`);
    } catch (err) {
        console.error('Could not read what was deleted:', err);
        return; // what is shown stays
    }
    const drawn = JSON.stringify(entries);
    if (drawn === drawnDeleted) return;
    drawnDeleted = drawn;
    const focused = card.contains(document.activeElement) && document.activeElement;
    card.hidden = !entries.length;
    const list = document.getElementById('deleted-list');
    list.replaceChildren(...entries.map(deletedRow));
    if (focused && !focused.isConnected || focused && card.hidden) {
        (list.querySelector(`[data-number="${focused.dataset.number}"]`) || list.querySelector('button')
            || document.getElementById('archive-search-input')).focus();
    }
}

function deletedRow({ number, at, kind, title, project, count }) {
    const row = document.createElement('li');
    const what = document.createElement('div');
    const name = document.createElement('strong');
    name.textContent = title;
    const where = document.createElement('span');
    const subtasks = kind === 'task' ? count - 1 : count;
    where.textContent = [
        kind === 'project' ? 'Project' : kind === 'section' ? `Section of ${project}` : project,
        subtasks > 0 && countOf(subtasks, kind === 'task' ? 'subtask' : 'task'),
        `deleted ${formatDateTimeDMY(new Date(`${at.replace(' ', 'T')}Z`))}`,
    ].filter(Boolean).join(' · ');
    what.append(name, where);
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-secondary-sm';
    button.textContent = 'Bring back';
    button.setAttribute('aria-label', `Bring back ${title}`);
    button.dataset.number = number;
    let busy = false; // not disabled, which would lose the focus
    button.onclick = async () => {
        if (busy) return;
        busy = true;
        const { error } = await sendChange(`/deleted/${number}/bring-back`);
        showToast(error ? `Could not bring back \u201c${title}\u201d: ${error}` : `\u201c${title}\u201d is back`);
        busy = false;
        await syncAllData();
        await renderAnalytics();
    };
    row.append(what, button);
    return row;
}

async function forgetDeleted() {
    if (!confirm('Delete everything on this list for good? It can then only come back from a backup.')) return;
    const { error } = await sendChange('/deleted', undefined, 'DELETE');
    if (error) showToast(`The list was not emptied: ${error}`);
    await renderDeleted();
}

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('btn-forget-deleted').onclick = forgetDeleted;
});

// How each logged action reads, and its icon and colour.
const ACTIVITY = {
    created: ['created', 'fa-plus act-created'],
    edited: ['edited', 'fa-pencil act-edited'],
    completed: ['completed', 'fa-check act-completed'],
    uncompleted: ['uncompleted', 'fa-rotate-left act-edited'],
    deleted: ['deleted', 'fa-trash act-deleted'],
    brought_back: ['brought back', 'fa-rotate-left act-edited'],
    unarchived: ['unarchived', 'fa-rotate-left act-edited'],
    project_created: ['created project', 'fa-folder-plus act-created'],
    project_deleted: ['deleted project', 'fa-folder-minus act-deleted'],
    section_created: ['created section', 'fa-plus act-created'],
    section_renamed: ['renamed section', 'fa-pencil act-edited'],
    section_deleted: ['deleted section', 'fa-trash act-deleted'],
    backup_created: ['made backup', 'fa-box-archive act-created'],
    backup_restored: ['restored backup', 'fa-rotate-left act-edited'],
    template_exported: ['saved template', 'fa-file-export act-created'],
    template_imported: ['applied template', 'fa-file-import act-edited'],
};

function describeActivity(action) {
    const [text, iconClass] = ACTIVITY[action] || [action.replaceAll('_', ' '), 'fa-pencil act-edited'];
    return { text: escapeHtml(text), iconClass };
}

async function fetchActivityLogs() {
    try {
        const res = await fetch(`${API_BASE}/activity`);
        const logs = await res.json();
        
        const listEl = document.getElementById('stats-activity-timeline');
        listEl.innerHTML = '';
        
        if (logs.length === 0) {
            listEl.innerHTML = '<div class="input-tip">No history logs recorded yet.</div>';
            return;
        }
        
        logs.forEach(log => {
            const item = document.createElement('div');
            item.className = 'activity-log-item';
            
            const { iconClass, text: actionText } = describeActivity(log.action);
            
            const timeFormatted = formatDateTimeDMY(new Date(log.timestamp + 'Z'));
            
            item.innerHTML = `
                <div class="activity-log-icon ${iconClass.split(' ')[1]}">
                    <i class="fa-solid ${iconClass.split(' ')[0]}"></i>
                </div>
                <div class="activity-log-details">
                    <div class="activity-log-title">
                        You <strong>${actionText}</strong> <code>${escapeHtml(log.task_title)}</code>
                        <span>in <i class="fa-solid fa-folder-open"></i> ${escapeHtml(log.project)}</span>
                    </div>
                    <div class="activity-log-time">${timeFormatted}</div>
                </div>
            `;
            
            listEl.appendChild(item);
        });
    } catch (err) {
        console.error("Error fetching logs:", err);
    }
}
