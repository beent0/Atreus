// Draws the active view, the sidebar, and the lists of tasks in projects, Today and Upcoming.
// Shares the globals of app.js and the other scripts.

// ================= VIEW RENDERING ENGINES =================

function renderActiveView(completedId = null) {
    moveRows(drawActiveView, completedId);
}

function drawActiveView() {
    drawLogbook();
    const plan = drawBattery();
    switch (state.activeView) {
        case 'search':
            renderSearch();
            refreshSearchArchive();
            break;
        case 'inbox':
            renderProjectTasks('Inbox');
            break;
        case 'today':
            const todayStr = getTodayISO();
            renderTasksList(state.tasks.filter(t => t.due_date && t.due_date <= todayStr && !t.completed && !waitsOnOthers(t)));
            drawAroundToday(plan);
            break;
        case 'upcoming':
            renderUpcomingTimeline();
            break;
        case 'calendar':
            renderCalendar();
            break;
        case 'year':
            renderYear();
            break;
        case 'filters':
            // Query results are shown in the tasks panel.
            if (document.getElementById('view-tasks').classList.contains('active')) runFilterQuery();
            else renderLabelsCloud();
            break;
        case 'analytics':
            renderAnalytics();
            break;
        case 'matrix':
            renderPriorityMatrix();
            break;
        case 'backups':
            fetchBackups();
            break;
        case 'review':
            renderReview();
            break;
        case 'workload':
            renderWorkload();
            break;
        default:
            // Render specific project
            if (state.activeProject) {
                renderProjectTasks(state.activeProject);
            }
            break;
    }
}

// The sidebar entry of the view that is open, for the eye and for a screen reader.
function markCurrent(item, control, current) {
    item.classList.toggle('active', current);
    if (current) control.setAttribute('aria-current', 'page');
    else control.removeAttribute('aria-current');
}

function nameDocument() {
    document.title = `${document.getElementById('current-view-title').textContent} - Atreus`;
}

// ----------------- SIDEBAR RENDER -----------------
function renderSidebar() {
    // 1. Update primary badge counts
    const inboxCount = state.tasks.filter(t => t.project === 'Inbox' && !t.completed).length;
    document.getElementById('badge-inbox-count').textContent = inboxCount || '';
    
    const todayStr = getTodayISO();
    const todayCount = state.tasks.filter(t => t.due_date && t.due_date <= todayStr && !t.completed && !waitsOnOthers(t)).length;
    document.getElementById('badge-today-count').textContent = todayCount || '';
    
    // 2. Populate Projects List
    const listEl = document.getElementById('sidebar-projects-list');
    // The list is rebuilt at every sync; a focused entry must stay focused.
    const focused = listEl.contains(document.activeElement) && {
        project: document.activeElement.closest('.project-item')?.dataset.project,
        control: document.activeElement.classList.contains('btn-project-menu') ? '.btn-project-menu' : '.project-item-left',
    };
    listEl.innerHTML = '';
    
    // Exclude Inbox from customizable projects list since it's hardcoded at top
    const projectsList = state.projects.filter(p => p.name !== 'Inbox');
    
    if (projectsList.length === 0) {
        listEl.innerHTML = '<li class="input-tip" style="padding: 10px 14px;">No custom projects</li>';
        return;
    }
    
    projectsList.forEach(p => {
        const li = document.createElement('li');
        li.className = `project-item ${state.activeProject === p.name ? 'active' : ''}`;
        li.dataset.project = p.name;
        
        li.innerHTML = `
            <button type="button" class="project-item-left">
                <span>${escapeHtml(p.name)}</span>
            </button>
            <div style="display:flex; align-items:center; gap:8px;">
                <span class="badge">${escapeHtml(p.active_count || '')}</span>
                <button type="button" class="btn-icon btn-project-menu" title="Actions for project ${escapeHtml(p.name)}" aria-label="Actions for project ${escapeHtml(p.name)}">
                    <i class="fa-solid fa-ellipsis"></i>
                </button>
            </div>
        `;
        
        li.querySelector('.btn-project-menu').onclick = (e) => {
            e.stopPropagation();
            showProjectContextMenu(e, p.name);
        };
        
        // Register drop zone for project item
        li.addEventListener('dragover', (e) => {
            e.preventDefault();
            li.classList.add('drag-over');
        });
        li.addEventListener('dragleave', () => {
            li.classList.remove('drag-over');
        });
        li.addEventListener('drop', async (e) => {
            e.preventDefault();
            li.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = asChanged(taskId);
            if (!task || task.project === p.name) return;
            
            await moveTask(task, { project: p.name, section: '' }); // top level of the new project
        });
        
        markCurrent(li, li.querySelector('.project-item-left'), state.activeProject === p.name);
        li.onclick = () => switchView('project', p.name);
        listEl.appendChild(li);
        if (focused && focused.project === p.name) li.querySelector(focused.control)?.focus({ preventScroll: true });
    });
}

// ----------------- LISTENERS -----------------
// Handlers are attached in code: data in an inline onclick string cannot be made safe by escaping.
// A click handled here goes no further, so the row and the document do not also react.
function onClickOnly(el, handler) {
    el.onclick = (e) => {
        e.stopPropagation();
        handler();
    };
}

// The buttons at the end of a task row, the same in every view that lists tasks.
function addRowActions(item, task) {
    const actions = document.createElement('div');
    actions.className = 'task-actions';
    actions.innerHTML = `
        <button type="button" class="btn-icon" data-action="reschedule" title="Reschedule" aria-label="Reschedule ${escapeHtml(task.title)}">
            <i class="fa-regular fa-calendar"></i>
        </button>
        <button type="button" class="btn-icon" data-action="more" title="More actions" aria-label="More actions for ${escapeHtml(task.title)}">
            <i class="fa-solid fa-ellipsis"></i>
        </button>
    `;
    onClickOnly(actions.querySelector('[data-action="reschedule"]'), () => openRescheduleSheet(task.id));
    actions.querySelector('[data-action="more"]').onclick = (e) => {
        e.stopPropagation();
        showTaskContextMenu(e, task.id);
    };
    item.appendChild(actions);
}

const PRIORITY_NAMES = { 1: 'high', 2: 'medium', 3: 'low' };

function bindTaskItem(item, task) {
    item.dataset.priority = task.priority;
    const name = PRIORITY_NAMES[task.priority];
    item.querySelector('.task-checkbox').setAttribute('aria-label',
        `${task.completed ? 'Reopen' : 'Complete'} ${task.title}` + (name ? `, priority ${task.priority} (${name})` : ''));
    addRowActions(item, task);
    onClickOnly(item.querySelector('.task-checkbox'), () => toggleTaskComplete(task.id));
    item.querySelector('.task-details').onclick = () => openEditTaskModal(task.id);
}

// ----------------- TASKS LIST RENDERING -----------------
// The completed tasks still in a project's file are listed after the open ones.
function renderProjectTasks(project) {
    const tasks = state.tasks.filter(t => t.project === project);
    renderTasksList(tasks.filter(t => !t.completed), tasks.filter(t => t.completed));
}

// The sorted tasks with each subtask under its parent, one level deeper. One whose parent is
// not in the list stands on its own.
function nestSubtasks(sorted) {
    const listed = new Set(sorted.map(t => t.id));
    const under = new Map();
    for (const task of sorted) {
        const parent = listed.has(task.parent_id) ? task.parent_id : null;
        under.set(parent, [...(under.get(parent) || []), task]);
    }
    const rows = [];
    const add = (parent, depth) => {
        const tasks = under.get(parent) || [];
        under.delete(parent); // an ID listed twice shows its subtasks once
        for (const task of tasks) {
            rows.push({ task, depth });
            add(task.id, depth + 1);
        }
    };
    add(null, 0);
    return rows;
}

// Section names are trimmed, so none can be this one.
const COMPLETED_GROUP = ' completed';

function renderTasksList(taskList, completed = []) {
    const flowEl = document.getElementById('tasks-list-content');
    flowEl.innerHTML = '';
    
    if (state.activeProject) {
        flowEl.classList.add('board-layout');
    } else {
        flowEl.classList.remove('board-layout');
    }
    
    // Group tasks by section
    const sections = new Map(); // an object would list names that are numbers first
    if (state.activeProject && state.activeProjectSections) {
        state.activeProjectSections.forEach(sec => {
            sections.set(sec, []);
        });
        taskList.forEach(task => {
            const secName = task.section || 'Default';
            if (!sections.has(secName)) sections.set(secName, []);
            sections.get(secName).push(task);
        });
    } else if (state.activeView === 'today' && taskList.some(t => isOverdue(t.due_date))) {
        sections.set('Overdue', taskList.filter(t => isOverdue(t.due_date)));
        sections.set('Today', taskList.filter(t => !isOverdue(t.due_date)));
    } else {
        // Flat list view: keep all tasks in a single default list
        sections.set('Default', taskList);
    }
    
    if (completed.length) {
        if (!state.activeProject && !taskList.length) sections.delete('Default');
        sections.set(COMPLETED_GROUP, completed);
    }
    
    if (!taskList.length && !completed.length && state.offline && isOnDevice()) {
        flowEl.innerHTML = `
            <div class="empty-placeholder">
                <i class="fa-solid fa-triangle-exclamation empty-icon"></i>
                <h3>Atreus could not read your tasks</h3>
                <p>They are still on this phone. Close Atreus and open it again.</p>
            </div>
        `;
        return;
    }
    
    if (!taskList.length && !completed.length && state.offline) {
        flowEl.innerHTML = `
            <div class="empty-placeholder">
                <i class="fa-solid fa-plug-circle-xmark empty-icon"></i>
                <h3>Not connected</h3>
                <p>Atreus cannot reach your server. Check the server address in Settings.</p>
                <button type="button" class="btn btn-primary">Open Settings</button>
            </div>
        `;
        flowEl.querySelector('button').onclick = () => switchView('settings');
        return;
    }
    
    if (!taskList.length && !completed.length && !state.activeProject) {
        flowEl.innerHTML = `
            <div class="empty-placeholder">
                <i class="fa-solid fa-circle-check empty-icon" style="color:var(--accent);"></i>
                <h3>All Clear!</h3>
                <p>No active tasks found in this view.</p>
            </div>
        `;
        return;
    }
    
    // Render each section block
    sections.forEach((sectionTasks, secName) => {
        const secBlock = document.createElement('div');
        const isDone = secName === COMPLETED_GROUP;
        secBlock.className = `section-block ${isDone ? 'completed-group' : ''}`;
        secBlock.dataset.section = secName.trim();
        
        const onToday = !state.activeProject && state.activeView === 'today';

        // Register drop zone for section block. Only a project shows its sections: a flat list and
        // Today's groups have none to file a task in, and Completed is a state.
        const takesDrops = state.activeProject && !isDone;
        secBlock.addEventListener('dragover', (e) => {
            if (!takesDrops) return;
            e.preventDefault();
            secBlock.classList.add('drag-over');
        });
        
        secBlock.addEventListener('dragleave', () => {
            secBlock.classList.remove('drag-over');
        });
        
        secBlock.addEventListener('drop', async (e) => {
            e.preventDefault();
            secBlock.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = asChanged(taskId);
            if (!task || !takesDrops) return;
            if (task.project === state.activeProject && (task.section || 'Default') === secName) return;
            
            await moveTask(task, { project: state.activeProject, section: secName === 'Default' ? '' : secName });
        });
        
        if (isDone) {
            const titleEl = document.createElement('div');
            titleEl.className = 'section-block-title';
            titleEl.textContent = 'Completed';
            secBlock.appendChild(titleEl);
        } else if (state.activeProject) {
            const titleEl = document.createElement('div');
            titleEl.className = 'section-block-title';
            
            const titleText = document.createElement('span');
            titleText.textContent = secName === 'Default' ? 'Tasks' : secName;
            titleEl.appendChild(titleText);
            
            const actionsEl = document.createElement('div');
            actionsEl.className = 'section-actions';
            
            // Add Task Button
            const btnAddTask = document.createElement('button');
            btnAddTask.className = 'btn-section-action';
            btnAddTask.title = "Add Task to this Section";
            btnAddTask.setAttribute('aria-label', btnAddTask.title);
            btnAddTask.innerHTML = '<i class="fa-solid fa-plus"></i>';
            btnAddTask.onclick = (e) => {
                e.stopPropagation();
                openAddTaskModalForSection(state.activeProject, secName);
            };
            actionsEl.appendChild(btnAddTask);
            
            if (secName !== 'Default' && secName !== 'Tasks') {
                // Rename Button
                const btnRename = document.createElement('button');
                btnRename.className = 'btn-section-action';
                btnRename.title = "Rename Section";
                btnRename.setAttribute('aria-label', btnRename.title);
                btnRename.innerHTML = '<i class="fa-regular fa-edit"></i>';
                btnRename.onclick = (e) => {
                    e.stopPropagation();
                    triggerRenameSection(state.activeProject, secName);
                };
                actionsEl.appendChild(btnRename);
                
                // Delete Button
                const btnDelete = document.createElement('button');
                btnDelete.className = 'btn-section-action btn-section-delete';
                btnDelete.title = "Delete Section and Tasks";
                btnDelete.setAttribute('aria-label', btnDelete.title);
                btnDelete.innerHTML = '<i class="fa-regular fa-trash-can"></i>';
                btnDelete.onclick = (e) => {
                    e.stopPropagation();
                    triggerDeleteSection(state.activeProject, secName);
                };
                actionsEl.appendChild(btnDelete);
            }
            titleEl.appendChild(actionsEl);
            secBlock.appendChild(titleEl);
        }
        
        if (onToday && !isDone && secName !== 'Default') {
            secBlock.appendChild(todayGroupTitle(secName, sectionTasks));
        }
        
        const flow = document.createElement('div');
        flow.className = 'tasks-flow';
        
        let sorted = sortTasks(sectionTasks);
        // What is left of today runs by the clock; the rest keeps the chosen order.
        if (onToday && secName !== 'Overdue') {
            sorted = sorted.sort((a, b) => timeOfDay(a).localeCompare(timeOfDay(b)));
        }
        
        // Today runs by the clock and a query picks tasks out of their notes, so both stay flat.
        const nests = !isDone && (state.activeProject || state.activeView === 'inbox');
        const rows = nests ? nestSubtasks(sorted) : sorted.map(task => ({ task, depth: 0 }));
        
        if (rows.length === 0) {
            secBlock.classList.add('section-empty');
            const emptySec = document.createElement('div');
            emptySec.className = 'empty-section-tip';
            emptySec.innerHTML = `<span style="color:var(--text-muted); font-size:13px; font-style:italic;">No tasks in this section.</span>`;
            flow.appendChild(emptySec);
        } else {
            rows.forEach(({ task, depth }) => flow.appendChild(taskRow(task, { onToday, depth })));
        }
        
        secBlock.appendChild(flow);
        flowEl.appendChild(secBlock);
    });
    
    // Add Section button at the bottom of the project view
    if (state.activeProject) {
        const addSecContainer = document.createElement('div');
        addSecContainer.className = 'add-section-container';
        
        const btnAddSec = document.createElement('button');
        btnAddSec.className = 'btn btn-secondary-sm';
        btnAddSec.style.marginTop = '16px';
        btnAddSec.style.width = '100%';
        btnAddSec.style.justifyContent = 'center';
        btnAddSec.style.gap = '8px';
        btnAddSec.innerHTML = '<i class="fa-solid fa-plus"></i> Add Section';
        btnAddSec.onclick = () => {
            triggerAddSection(state.activeProject);
        };
        addSecContainer.appendChild(btnAddSec);
        flowEl.appendChild(addSecContainer);
    }
}

// The order chosen in Settings; completed tasks last.
function sortTasks(tasks) {
    const sortOrder = (state.settings && state.settings.task_sort_order) || 'priority_then_due';
    return tasks.sort((a, b) => {
        if (a.completed !== b.completed) return a.completed ? 1 : -1;
        
        if (sortOrder === 'due_then_priority') {
            if (a.due_date && b.due_date) {
                if (a.due_date !== b.due_date) return a.due_date.localeCompare(b.due_date);
            } else if (a.due_date || b.due_date) {
                return a.due_date ? -1 : 1;
            }
            return a.priority - b.priority;
        } else if (sortOrder === 'project_then_priority') {
            const projA = a.project || '';
            const projB = b.project || '';
            if (projA !== projB) return projA.localeCompare(projB);
            return a.priority - b.priority;
        } else {
            // priority_then_due
            if (a.priority !== b.priority) return a.priority - b.priority;
            if (a.due_date && b.due_date) return a.due_date.localeCompare(b.due_date);
            return a.due_date ? -1 : b.due_date ? 1 : 0;
        }
    });
}

// A row of a list, as in the Inbox, Today, a project and Search.
function taskRow(task, { onToday = false, depth = 0 } = {}) {
    const item = document.createElement('div');
    const prioColor = task.priority === 1 ? 'var(--prio-1)' : 
                     task.priority === 2 ? 'var(--prio-2)' : 
                     task.priority === 3 ? 'var(--prio-3)' : 'var(--prio-4)';
                     
    if (depth > 3) item.style.marginLeft = `${84 + 8 * (depth - 3)}px`; // smaller steps, for a phone
    item.className = `task-item indent-${Math.min(depth, 3)} ${task.completed ? 'completed' : ''} ${task.deadline ? 'deadline-task' : ''}`;
    item.dataset.taskId = task.id;
    item.style.setProperty('--prio-color', prioColor);
    
    // Enable dragging
    item.draggable = true;
    item.addEventListener('dragstart', (e) => {
        e.dataTransfer.setData('text/plain', task.id);
        e.dataTransfer.setData('source-project', task.project);
        e.dataTransfer.setData('source-view', 'list');
        item.classList.add('dragging');
    });
    item.addEventListener('dragend', () => {
        item.classList.remove('dragging');
    });
    
    // Build task tags list
    let tagsHtml = '';
    
    tagsHtml += dateTags(task, onToday ? getTodayISO() : null);
    
    // Recur tag
    if (task.recurring) {
        tagsHtml += `
            <span class="task-tag recur-tag">
                <i class="fa-solid fa-arrows-rotate"></i> ${escapeHtml(task.recurring)}
            </span>
        `;
    }
    
    // Label tags
    if (task.labels && task.labels.length > 0) {
        task.labels.filter(l => l.toLowerCase() !== WAITING_LABEL).forEach(l => {
            tagsHtml += `
                <span class="task-tag">
                    <i class="fa-solid fa-tag"></i> ${escapeHtml(l)}
                </span>
            `;
        });
    }
    
    // Project tag (only show if not inside project view)
    if (!state.activeProject) {
        tagsHtml += `
            ${projectTag(task)}
        `;
        
        if (task.section && task.section !== 'Default' && task.section !== 'Tasks') {
            tagsHtml += `
                <span class="task-tag section-tag">
                    <i class="fa-solid fa-bars-staggered"></i> ${escapeHtml(task.section)}
                </span>
            `;
        }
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
            <button class="task-checkbox">
                <i class="fa-solid fa-check"></i>
            </button>
        </div>
        <div class="task-details">
            <div class="task-title">${escapeHtml(task.title)}</div>
            <div class="task-meta">
                ${tagsHtml}
            </div>
            ${commentsHtml}
        </div>
    `;
    
    bindTaskItem(item, task);
    return item;
}

// The Inbox is where a task with no project is, so a row does not say it.
function projectTag(task) {
    if (task.project === 'Inbox') return '';
    return `<span class="task-tag project-tag"><i class="fa-solid fa-folder-open"></i> ${escapeHtml(task.project)}</span>`;
}

// The date, time and deadline chips of a row. `impliedDate` is the day the list is headed
// by, which its rows do not repeat.
function dateTags(task, impliedDate = null) {
    let tags = '';
    const implied = task.due_date && task.due_date === impliedDate;
    if ((task.due_date && !implied) || task.due_time) {
        const dateStr = task.due_date && !implied ? formatDateFriendly(task.due_date) : '';
        const timeStr = task.due_time ? task.due_time : '';
        const displayDate = [dateStr, timeStr].filter(Boolean).join(' ');
        const isLate = task.due_date && isOverdue(task.due_date) && !task.completed;
        tags += `
            <span class="task-tag date-tag ${isLate ? 'overdue' : ''}">
                <i class="fa-regular fa-clock"></i> ${escapeHtml(displayDate)}
            </span>
        `;
    }
    
    const changes = changesOf(task);
    if (changes.some(c => c.decision)) {
        tags += '<span class="task-tag waiting-tag"><i class="fa-solid fa-circle-question"></i> Needs a decision</span>';
    } else if (task.waiting || changes.length) {
        tags += '<span class="task-tag waiting-tag"><i class="fa-solid fa-cloud-arrow-up"></i> Not sent yet</span>';
    }
    return tags + othersTag(task) + deadlineTag(task) + durationTag(task);
}

function durationTag(task) {
    const duration = rowDuration(task);
    if (!duration) return '';
    return `
        <span class="task-tag duration-tag">
            <i class="fa-solid fa-hourglass-half" role="img" aria-label="Time estimate" title="Time estimate"></i> ${escapeHtml(duration)}
        </span>
    `;
}

function deadlineTag(task) {
    if (!task.is_deadline && !task.deadline) return '';
    const moment = deadlineMoment(task);
    const left = moment && !task.completed ? moment - new Date() : null;
    return `
        <span class="task-tag date-tag deadline-tag ${left !== null && left < 0 ? 'overdue' : ''}">
            <i class="fa-solid fa-triangle-exclamation" role="img" aria-label="Deadline" title="Deadline"></i> ${escapeHtml(deadlineText(task, left))}
        </span>
    `;
}

// What a deadline chip says beside its icon: the time left within a day of it, else its day and time.
function deadlineText({ deadline, due_time }, left) {
    if (left > 0 && left < 86400000) {
        const minutes = Math.round(left / 60000);
        const hours = Math.floor(minutes / 60);
        return `${hours ? `${hours}h ` : ''}${minutes % 60}m left`;
    }
    if (deadline && deadline.includes('-')) {
        const [date, time] = deadline.split(' ');
        return [formatDateFriendly(date), time].filter(Boolean).join(' ');
    }
    return deadline || due_time || 'Deadline';
}

// The time a task is set for today, sorting the ones without any after the rest.
function timeOfDay(task) {
    const [date] = (task.deadline || '').split(' ');
    const otherDay = date.includes('-') && date !== task.due_date;
    return (otherDay ? task.due_time : deadlineFormTime(task)) || '99:99';
}

function todayGroupTitle(name, tasks) {
    const title = document.createElement('div');
    title.className = `section-block-title today-group-title ${name === 'Overdue' ? 'overdue' : ''}`;
    title.innerHTML = `<h3>${name}</h3>`;
    if (name === 'Overdue') {
        const move = document.createElement('button');
        move.type = 'button';
        move.className = 'btn btn-secondary-sm';
        move.textContent = 'Move all to today';
        move.onclick = () => applyTaskChanges(
            tasks.map(t => ({ id: t.id, updates: dueDateChange(t, getTodayISO()) })),
            count => `Moved ${count === 1 ? '1 task' : `${count} tasks`} to today`);
        title.appendChild(move);
    }
    return title;
}

// ----------------- SECTION MANAGEMENT ACTIONS -----------------
function openAddTaskModalForSection(projectName, sectionName) {
    return openAddTaskModal(null, projectName, sectionName);
}

async function triggerAddSection(projectName) {
    const name = prompt("Enter new section name:");
    if (!name) return;
    const trimmed = name.trim();
    if (!trimmed) return;
    
    await finishDeletions();
    try {
        const res = await fetch(`${API_BASE}/projects/${encodeURIComponent(projectName)}/sections`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: trimmed })
        });
        const result = await res.json();
        if (result.status === 'success') {
            await syncAllData();
        } else {
            alert(`Could not add section: ${whyRefused(result)}`);
        }
    } catch (err) {
        console.error(err);
        alert("Error adding section");
    }
}

async function triggerRenameSection(projectName, oldName) {
    const newName = prompt(`Rename section "${oldName}" to:`, oldName);
    if (!newName) return;
    const trimmed = newName.trim();
    if (!trimmed || trimmed === oldName) return;
    
    await finishDeletions();
    try {
        const res = await fetch(`${API_BASE}/projects/${encodeURIComponent(projectName)}/sections`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ old_name: oldName, new_name: trimmed })
        });
        const result = await res.json();
        if (result.status === 'success') {
            await syncAllData();
        } else {
            alert(`Could not rename section: ${whyRefused(result)}`);
        }
    } catch (err) {
        console.error(err);
        alert("Error renaming section");
    }
}

async function triggerDeleteSection(projectName, sectionName) {
    if (!await completionsSaved(projectName)) return;
    const covers = t => t.project === projectName && (t.section || 'Default') === sectionName;
    const name = `\u201c${sectionName}\u201d`;
    if (!confirm(`Delete the section ${name}, its ${countOfTasks(state.tasks.filter(covers), 'task')} and any other text under its heading?`)) return;
    deleteWithUndo({
        url: `/projects/${encodeURIComponent(projectName)}/sections/${encodeURIComponent(sectionName)}`,
        name: `the section ${name}`, covers, project: projectName, section: sectionName,
    });
}

// ----------------- UPCOMING RENDERING -----------------
function renderUpcomingTimeline() {
    const listEl = document.getElementById('upcoming-timeline-content');
    listEl.innerHTML = '';
    
    // Group active tasks by next 7 days
    const today = new Date();
    const days = [];
    
    for (let i = 0; i < 7; i++) {
        const d = new Date();
        d.setDate(today.getDate() + i);
        const iso = toLocalISO(d);
        
        const tasks = state.tasks.filter(t => t.due_date === iso && !t.completed)
            .sort((a, b) => timeOfDay(a).localeCompare(timeOfDay(b)));
        
        days.push({
            dateStr: iso,
            label: i === 0 ? 'Today' : i === 1 ? 'Tomorrow' : d.toLocaleDateString('en-US', { weekday: 'long' }),
            dateFormatted: formatDateDMY(iso),
            tasks
        });
    }
    
    // Check if there are overdue tasks
    const overdueTasks = state.tasks.filter(t => t.due_date && t.due_date < getTodayISO() && !t.completed);
    
    if (overdueTasks.length > 0) {
        // Prepend Overdue block
        const overdueBlock = document.createElement('div');
        overdueBlock.className = 'timeline-day-block';
        
        overdueBlock.innerHTML = `
            <div class="timeline-day-header" style="border-color: var(--war);">
                <span style="color:var(--war-text);">Overdue Tasks</span>
                <span>Attention required</span>
            </div>
            <div class="tasks-flow" id="overdue-flow-content"></div>
        `;
        listEl.appendChild(overdueBlock);
        
        // Render overdue tasks in it
        const originalActive = state.activeProject;
        state.activeProject = null; // force project tag labels
        overdueTasks.sort((a, b) => a.due_date.localeCompare(b.due_date) || timeOfDay(a).localeCompare(timeOfDay(b)));
        renderTasksListIntoFlow(overdueTasks, overdueBlock.querySelector('.tasks-flow'));
        state.activeProject = originalActive;
    }
    
    // Render 7 days blocks
    days.forEach(day => {
        const block = document.createElement('div');
        block.className = 'timeline-day-block';
        block.dataset.date = day.dateStr;
        
        block.innerHTML = `
            <div class="timeline-day-header">
                <span>${day.label}</span>
                <span>${day.dateFormatted}</span>
            </div>
            <div class="tasks-flow"></div>
        `;
        
        // Register drop zone for each timeline day block
        block.addEventListener('dragover', (e) => {
            e.preventDefault();
            block.classList.add('drag-over');
        });
        
        block.addEventListener('dragleave', () => {
            block.classList.remove('drag-over');
        });
        
        block.addEventListener('drop', async (e) => {
            e.preventDefault();
            block.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = state.tasks.find(t => t.id === taskId);
            if (task) await moveTask(task, { due_date: day.dateStr });
        });
        
        listEl.appendChild(block);
        
        if (day.tasks.length === 0) {
            block.querySelector('.tasks-flow').innerHTML = '<div class="input-tip" style="padding: 10px 0;">No scheduled tasks</div>';
        } else {
            const originalActive = state.activeProject;
            state.activeProject = null;
            renderTasksListIntoFlow(day.tasks, block.querySelector('.tasks-flow'), day.dateStr);
            state.activeProject = originalActive;
        }
    });
}

function renderTasksListIntoFlow(taskList, flowEl, impliedDate = null) {
    taskList.forEach(task => {
        const item = document.createElement('div');
        const prioColor = task.priority === 1 ? 'var(--prio-1)' : 
                         task.priority === 2 ? 'var(--prio-2)' : 
                         task.priority === 3 ? 'var(--prio-3)' : 'var(--prio-4)';
                         
        item.className = `task-item ${task.completed ? 'completed' : ''} ${task.deadline ? 'deadline-task' : ''}`;
        item.dataset.taskId = task.id;
        item.style.setProperty('--prio-color', prioColor);
        
        // Enable dragging in timeline flow
        item.draggable = true;
        item.addEventListener('dragstart', (e) => {
            e.dataTransfer.setData('text/plain', task.id);
            e.dataTransfer.setData('source-project', task.project);
            e.dataTransfer.setData('source-view', 'upcoming');
            item.classList.add('dragging');
        });
        item.addEventListener('dragend', () => {
            item.classList.remove('dragging');
        });
        
        item.innerHTML = `
            <div class="task-checkbox-container">
                <button class="task-checkbox">
                    <i class="fa-solid fa-check"></i>
                </button>
            </div>
            <div class="task-details">
                <div class="task-title">${escapeHtml(task.title)}</div>
                <div class="task-meta">
                    ${dateTags(task, impliedDate)}
                    ${projectTag(task)}
                    ${task.recurring ? `<span class="task-tag recur-tag"><i class="fa-solid fa-arrows-rotate"></i> ${escapeHtml(task.recurring)}</span>` : ''}
                </div>
            </div>
        `;
        bindTaskItem(item, task);
        flowEl.appendChild(item);
    });
}

// ----------------- CALENDAR RENDERING -----------------
