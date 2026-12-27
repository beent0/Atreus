// The filter queries, the saved filters and the label cloud.
// Shares the globals of app.js and the other scripts.

// ================= CUSTOM FILTER QUERY ENGINE =================
function evaluateTaskQuery(task, queryStr) {
    if (!queryStr || queryStr.trim() === "") return true;
    
    const todayStr = getTodayISO();
    
    const resolveTerm = (term) => {
        term = term.trim().toLowerCase();
        
        if (term === "today") {
            return task.due_date === todayStr;
        }
        if (term === "tomorrow") {
            return task.due_date === getTomorrowISO();
        }
        if (term === "overdue") {
            return task.due_date && task.due_date < todayStr && !task.completed;
        }
        if (term.startsWith("p") && term.length === 2 && ["1","2","3","4"].includes(term[1])) {
            return task.priority === parseInt(term[1]);
        }
        if (term.startsWith("@")) {
            const label = term.substring(1);
            return task.labels && task.labels.map(l => l.toLowerCase()).includes(label);
        }
        if (term.startsWith("#")) {
            const projName = term.substring(1);
            return task.project && task.project.toLowerCase() === projName;
        }
        
        // General text search
        return (task.title && task.title.toLowerCase().includes(term)) || 
               (task.project && task.project.toLowerCase().includes(term));
    };

    // Parse Logical Operators
    if (queryStr.includes("|")) {
        // A side with nothing on it, as after a tap on the | chip, adds no tasks
        return queryStr.split("|").filter(sub => sub.trim()).some(sub => evaluateTaskQuery(task, sub));
    }
    if (queryStr.includes("&")) {
        return queryStr.split("&").every(sub => evaluateTaskQuery(task, sub));
    }
    
    let isNegated = false;
    let cleanQuery = queryStr.trim();
    if (cleanQuery.startsWith("!")) {
        isNegated = true;
        cleanQuery = cleanQuery.substring(1).trim();
    }
    
    const result = resolveTerm(cleanQuery);
    return isNegated ? !result : result;
}

function renderLabelsCloud() {
    const cloudEl = document.getElementById('labels-cloud-content');
    cloudEl.innerHTML = '';
    
    // Aggregate tags
    const tags = {};
    state.tasks.forEach(t => {
        if (t.labels) {
            t.labels.forEach(l => {
                tags[l] = (tags[l] || 0) + 1;
            });
        }
    });
    
    const sortedTags = Object.keys(tags).sort();
    
    if (sortedTags.length === 0) {
        cloudEl.innerHTML = '<div class="input-tip">No tags indexed in your Markdown files. Add #hashtags to task contents.</div>';
        return;
    }
    
    sortedTags.forEach(t => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'cloud-tag';
        btn.innerHTML = `<i class="fa-solid fa-at"></i> ${escapeHtml(t)} <span class="badge" style="background:rgba(0,0,0,0.2); border:none; margin-left:6px;">${tags[t]}</span>`;
        btn.onclick = () => {
            // Apply tag filter in text box
            document.getElementById('filter-query-input').value = `@${t}`;
            runFilterQuery();
        };
        cloudEl.appendChild(btn);
    });
}

function runFilterQuery() {
    const query = document.getElementById('filter-query-input').value.trim();
    // Read without them, the answer would look right and be wrong: the query stays on screen instead.
    const refused = /[()]/.test(query);
    document.getElementById('filter-query-error').hidden = !refused;
    if (!query || refused) return;
    // Run by hand: its panel is about to go, and the focus with it. A sync runs it again unseen.
    const byHand = document.getElementById('view-filters').classList.contains('active');
    
    const filtered = state.tasks.filter(t => evaluateTaskQuery(t, query));
    
    // Repurpose tasks view to display queried items
    state.activeView = 'filters';
    state.activeProject = null;
    
    // Render title
    document.getElementById('current-view-title').textContent = `Query Results`;
    document.getElementById('current-view-subtitle').textContent = `Query: "${query}" (Found ${filtered.length} matches)`;
    
    // Select correct viewport view
    document.querySelectorAll('.viewport .view-content').forEach(view => {
        view.classList.remove('active');
    });
    document.getElementById('view-tasks').classList.add('active');
    
    renderTasksList(filtered);
    nameDocument();
    sayIn('filter-status', `Found ${filtered.length} ${filtered.length === 1 ? 'match' : 'matches'}`);
    if (byHand) {
        const title = document.getElementById('current-view-title');
        title.tabIndex = -1;
        title.focus({ preventScroll: true });
    }
}

// ----------------- SAVED FILTERS -----------------
// An older server has none to give: then nothing about them is offered.
async function fetchFilters() {
    let filters = null;
    try {
        const res = await read('/filters');
        const body = res.ok && await res.json();
        if (Array.isArray(body)) filters = body;
    } catch (err) {
        console.error("Error fetching saved filters:", err);
    }
    showSavedFilters(filters);
}

function showSavedFilters(filters) {
    document.getElementById('btn-save-query').hidden = !filters;
    document.getElementById('sidebar-filters').hidden = !filters?.length;
    const list = document.getElementById('sidebar-filters-list');
    // A redraw would take the focus from under the keyboard
    const shown = JSON.stringify(filters || []);
    if (list.dataset.shown === shown) return;
    list.dataset.shown = shown;
    list.innerHTML = '';
    for (const { name, query } of filters || []) {
        const item = document.createElement('li');
        item.className = 'saved-filter';
        item.innerHTML = `<button type="button" class="nav-item saved-filter-open">${escapeHtml(name)}</button>
            <button type="button" class="btn-action-sm saved-filter-delete"><i class="fa-solid fa-xmark"></i></button>`;
        const [open, remove] = item.querySelectorAll('button');
        open.title = query;
        remove.setAttribute('aria-label', `Delete filter ${name}`);
        open.onclick = () => openSavedFilter(query);
        remove.onclick = () => {
            if (confirm(`Delete the filter \u201c${name}\u201d?`)) {
                changeFilters(`/filters?name=${encodeURIComponent(name)}`, { method: 'DELETE' });
            }
        };
        list.appendChild(item);
    }
}

async function openSavedFilter(query) {
    await switchView('filters');
    document.getElementById('filter-query-input').value = query;
    runFilterQuery();
}

async function changeFilters(path, options) {
    try {
        const res = await fetch(`${API_BASE}${path}`, options);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        showSavedFilters(await res.json());
    } catch (err) {
        console.error("Error saving filters:", err);
        showToast('The filters were not saved');
    }
}

function saveCurrentFilter() {
    const query = document.getElementById('filter-query-input').value.trim();
    if (!query) return;
    const name = prompt('Name this filter', query)?.trim();
    if (!name) return;
    changeFilters('/filters', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, query }),
    });
}

// Chips write into the query: a symbol waits for its word, a word or operator is followed by a space
function addToQuery(input, word) {
    const before = input.value;
    const glued = !before || /[\s@#!]$/.test(before);
    input.value = `${before}${glued ? '' : ' '}${word}${/^[@#!]$/.test(word) ? '' : ' '}`;
    input.focus();
    input.dispatchEvent(new Event('input'));
}

// ----------------- SEARCH -----------------
// Text as a search compares it: without case, accents (however they were typed), or the
// shape of a Greek sigma at the end of a word.
