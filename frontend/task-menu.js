// The menus of a task and a project, and the Reschedule sheet.
// Shares the globals of app.js and the other scripts.

// ================= CUSTOM CONTEXT MENU CONTROLLER =================

function getNextWeekISO() {
    return addDaysISO(7);
}

function updateTaskSingleField(taskId, updates) {
    return changeTask(taskId, updates, 'Saved', 'Could not save');
}

// The dates offered by the reschedule sheet and the task menu.
const DATE_CHOICES = {
    'today': getTodayISO,
    'tomorrow': getTomorrowISO,
    'next-week': getNextWeekISO,
    'no-date': () => null,
};

// The day a choice means, as "Wed 04/03".
function choiceDate(choice) {
    const iso = DATE_CHOICES[choice]();
    const [, month, day] = iso.split('-');
    const weekday = new Date(`${iso}T00:00`).toLocaleDateString('en-US', { weekday: 'short' });
    return `${weekday} ${day}/${month}`;
}

let reschedulingTaskId = null;
let applyReschedule = null; // what to do with the day that is picked

function openRescheduleSheet(taskId, apply = updates => updateTaskSingleField(taskId, updates)) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task, 'edit')) return;
    reschedulingTaskId = taskId;
    applyReschedule = apply;
    document.getElementById('reschedule-task-title').textContent = task.title;
    document.getElementById('reschedule-date').value = getTodayISO();
    document.querySelectorAll('#reschedule-sheet [data-date-choice]').forEach(button => {
        const date = button.querySelector('.choice-date');
        if (date) date.textContent = choiceDate(button.dataset.dateChoice);
    });
    showDialog('reschedule-sheet');
    openOverlay('reschedule', closeRescheduleSheet);
}

function closeRescheduleSheet() {
    hideDialog('reschedule-sheet');
    closeOverlay('reschedule');
}

function reschedule(dueDate) {
    closeRescheduleSheet();
    applyReschedule({ due_date: dueDate });
}

function setupRescheduleSheet() {
    const sheet = document.getElementById('reschedule-sheet');
    sheet.onclick = (e) => {
        if (e.target === sheet) closeRescheduleSheet();
    };
    document.getElementById('btn-reschedule-close').onclick = closeRescheduleSheet;
    sheet.querySelectorAll('[data-date-choice]').forEach(button => {
        button.onclick = () => reschedule(DATE_CHOICES[button.dataset.dateChoice]());
    });
    document.getElementById('reschedule-date-save').onclick = () => {
        // A half-typed date reads as empty, which must not clear the due date.
        const picked = document.getElementById('reschedule-date').value;
        if (picked) reschedule(picked);
    };
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeRescheduleSheet();
    });
}

async function duplicateTask(taskId) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task) || waitsToMove(task)) return;
    // The server copies the whole block: the API cannot create a subtask.
    const url = `/tasks/${encodeURIComponent(task.project)}/${task.id}/duplicate`;
    await sayChange(await sendChange(url),
        `Duplicated \u201c${task.title}\u201d`, `Could not duplicate \u201c${task.title}\u201d`);
}

function getContextMenuElement() {
    let menuEl = document.getElementById('custom-context-menu');
    if (!menuEl) {
        menuEl = document.createElement('div');
        menuEl.id = 'custom-context-menu';
        menuEl.className = 'context-menu';
        menuEl.style.position = 'fixed';
        menuEl.style.zIndex = '10000';
        document.body.appendChild(menuEl);
    }
    return menuEl;
}

let menuOpener = null; // the place of the button that gets the focus back

function hideContextMenu() {
    const menuEl = document.getElementById('custom-context-menu');
    if (menuEl) {
        const hadFocus = menuEl.contains(document.activeElement);
        menuEl.style.display = 'none';
        if (hadFocus && menuOpener) focusPlace(menuOpener);
    }
    closeOverlay('menu');
}

function positionAndShowMenu(e, menuEl) {
    menuEl.style.display = 'block';
    menuEl.style.visibility = 'hidden';
    
    const menuWidth = menuEl.offsetWidth;
    const menuHeight = menuEl.offsetHeight;
    
    menuEl.style.visibility = 'visible';
    menuEl.style.display = 'none';
    
    // A button pressed from the keyboard has no pointer: the menu opens at the button.
    const byKeyboard = e.type === 'click' && e.detail === 0;
    const button = e.currentTarget instanceof HTMLButtonElement ? e.currentTarget : null;
    menuOpener = placeOf(button);
    const rect = byKeyboard && button?.getBoundingClientRect();
    const pressX = rect ? rect.left : e.clientX;
    const pressY = rect ? rect.bottom : e.clientY;
    let posX = pressX;
    let posY = pressY;
    
    if (posX + menuWidth > window.innerWidth) {
        posX = window.innerWidth - menuWidth - 10;
    }
    if (posY + menuHeight > window.innerHeight) {
        posY = window.innerHeight - menuHeight - 10;
    }
    
    if (posX < 10) posX = 10;
    if (posY < 10) posY = 10;
    
    menuEl.classList.remove('submenu-left');
    if (posX + menuWidth + 190 > window.innerWidth) {
        menuEl.classList.add('submenu-left');
    }
    
    menuEl.style.transformOrigin = `${pressX - posX}px ${pressY - posY}px`; // it opens from the press
    menuEl.style.left = posX + 'px';
    menuEl.style.top = posY + 'px';
    menuEl.style.display = 'block';
    openOverlay('menu', hideContextMenu);
    if (byKeyboard) menuEl.querySelector('[tabindex]')?.focus();
}

// The menu closes first, so what an action opens is the top layer.
function bindMenuActions(menuEl, actions) {
    menuEl.querySelectorAll('[data-action]').forEach(li => {
        li.tabIndex = 0;
        li.setAttribute('role', 'button');
        li.onkeydown = (e) => {
            if (e.key !== 'Enter' && e.key !== ' ') return;
            e.preventDefault();
            li.click();
        };
        li.onclick = () => {
            hideContextMenu();
            actions[li.dataset.action]();
        };
    });
}

function showTaskContextMenu(e, taskId) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task, 'edit')) return;
    
    const menuEl = getContextMenuElement();
    
    // In the Priority Matrix, what a drop on another box does, for those who cannot drag.
    const inMatrix = state.activeView === 'matrix' && !state.activeProject && !task.completed;
    const otherBoxes = inMatrix
        ? Object.keys(MATRIX_BOXES).filter(q => q !== quadrantOf(task, getTodayISO())) : [];
    const boxEntriesHtml = otherBoxes.map(q => `
        <li class="context-menu-item" data-action="box-${q}">
            <span class="menu-label">
                <i class="fa-solid fa-table-cells-large"></i> Move to ${MATRIX_BOXES[q]}
            </span>
        </li>
    `).join('');
    
    const projectsSubmenuHtml = state.projects.map((p, i) => `
        <li class="context-menu-item" data-action="move-${i}">
            <span class="menu-label">
                <i class="fa-solid fa-folder-open" style="color:var(--accent);"></i>
                ${escapeHtml(p.name)}
            </span>
        </li>
    `).join('');

    menuEl.innerHTML = `
        <li class="context-menu-item" data-action="edit">
            <span class="menu-label">
                <i class="fa-regular fa-pen-to-square"></i> Edit Task
            </span>
        </li>
        <li class="context-menu-item" data-action="toggle">
            <span class="menu-label">
                <i class="fa-solid fa-check-circle"></i> 
                ${task.completed ? 'Mark Uncomplete' : 'Complete Task'}
            </span>
        </li>
        
        ${task.completed ? '' : `
        <li class="context-menu-item" data-action="focus">
            <span class="menu-label">
                <i class="fa-solid fa-stopwatch"></i> Focus timer
            </span>
        </li>`}
        
        <div class="context-menu-divider"></div>
        
        <li class="context-menu-item">
            <span class="menu-label">
                <i class="fa-solid fa-flag" style="color: var(--prio-${escapeHtml(task.priority)});"></i> Priority
            </span>
            <i class="fa-solid fa-chevron-right submenu-arrow"></i>
            <ul class="context-menu-submenu">
                <li class="context-menu-item" data-action="priority-1">
                    <span class="menu-label"><i class="fa-solid fa-flag" style="color: var(--prio-1);"></i> Priority 1</span>
                </li>
                <li class="context-menu-item" data-action="priority-2">
                    <span class="menu-label"><i class="fa-solid fa-flag" style="color: var(--prio-2);"></i> Priority 2</span>
                </li>
                <li class="context-menu-item" data-action="priority-3">
                    <span class="menu-label"><i class="fa-solid fa-flag" style="color: var(--prio-3);"></i> Priority 3</span>
                </li>
                <li class="context-menu-item" data-action="priority-4">
                    <span class="menu-label"><i class="fa-solid fa-flag" style="color: var(--prio-4);"></i> Priority 4</span>
                </li>
            </ul>
        </li>
        
        <li class="context-menu-item">
            <span class="menu-label">
                <i class="fa-regular fa-calendar"></i> Due Date
            </span>
            <i class="fa-solid fa-chevron-right submenu-arrow"></i>
            <ul class="context-menu-submenu">
                <li class="context-menu-item" data-action="today">
                    <span class="menu-label"><i class="fa-solid fa-calendar-day" style="color: var(--accent);"></i> Today</span>
                </li>
                <li class="context-menu-item" data-action="tomorrow">
                    <span class="menu-label"><i class="fa-solid fa-sun" style="color: var(--accent);"></i> Tomorrow</span>
                </li>
                <li class="context-menu-item" data-action="next-week">
                    <span class="menu-label"><i class="fa-solid fa-calendar-days" style="color: var(--accent);"></i> Next Week</span>
                </li>
                <li class="context-menu-item" data-action="no-date">
                    <span class="menu-label"><i class="fa-solid fa-calendar-minus" style="color: var(--text-muted);"></i> No Date</span>
                </li>
                <div class="context-menu-divider"></div>
                <li class="context-menu-item" data-action="custom-date">
                    <span class="menu-label"><i class="fa-regular fa-calendar-plus"></i> Custom...</span>
                </li>
            </ul>
        </li>
        
        ${boxEntriesHtml}
        
        <li class="context-menu-item">
            <span class="menu-label">
                <i class="fa-solid fa-arrows-spin"></i> Move to Project
            </span>
            <i class="fa-solid fa-chevron-right submenu-arrow"></i>
            <ul class="context-menu-submenu" style="max-height: 250px; overflow-y: auto;">
                ${projectsSubmenuHtml}
            </ul>
        </li>
        
        <div class="context-menu-divider"></div>
        
        ${task.completed ? '' : `
        <li class="context-menu-item" data-action="subtask">
            <span class="menu-label">
                <i class="fa-solid fa-plus"></i> Add subtask
            </span>
        </li>`}

        <li class="context-menu-item" data-action="duplicate">
            <span class="menu-label">
                <i class="fa-regular fa-copy"></i> Duplicate
            </span>
        </li>
        
        <li class="context-menu-item" data-action="delete">
            <span class="menu-label" style="color: var(--war-text);">
                <i class="fa-regular fa-trash-can"></i> Delete Task
            </span>
        </li>
    `;
    
    const update = (fields) => updateTaskSingleField(taskId, fields);
    const actions = {
        'edit': () => openEditTaskModal(taskId),
        'toggle': () => toggleTaskComplete(taskId),
        'focus': () => startFocusTimer(task),
        'custom-date': () => openRescheduleSheet(taskId),
        'duplicate': () => duplicateTask(taskId),
        'subtask': () => openAddSubtaskModal(task),
        'delete': () => triggerDeleteTask(task.project, taskId),
    };
    [1, 2, 3, 4].forEach(priority => {
        actions[`priority-${priority}`] = () => update({ priority });
    });
    state.projects.forEach((p, i) => {
        // Its own project would only take it out of its section
        actions[`move-${i}`] = () => p.name !== task.project && update({ project: p.name, section: '' });
    });
    Object.entries(DATE_CHOICES).forEach(([choice, date]) => {
        actions[choice] = () => update({ due_date: date() });
    });
    otherBoxes.forEach(q => {
        actions[`box-${q}`] = () => {
            const now = state.tasks.find(t => t.id === taskId);
            if (now) moveToQuadrant(now, q);
        };
    });
    bindMenuActions(menuEl, actions);
    menuEl.querySelectorAll('.context-menu-submenu').forEach(submenu => {
        const entry = submenu.parentElement;
        entry.tabIndex = 0;
        entry.setAttribute('role', 'button');
        entry.setAttribute('aria-expanded', 'false');
        entry.addEventListener('keydown', (e) => {
            if (e.target !== entry || (e.key !== 'Enter' && e.key !== ' ')) return;
            e.preventDefault();
            entry.click();
        });
        entry.addEventListener('click', (click) => {
            if (submenu.contains(click.target)) return;
            entry.setAttribute('aria-expanded', String(entry.classList.toggle('open')));
            // One that flies out beside the menu is brought up from under the window's edge.
            submenu.style.top = '';
            if (getComputedStyle(submenu).position === 'absolute') {
                const under = submenu.getBoundingClientRect().bottom - window.innerHeight + 10;
                if (under > 0) submenu.style.top = `${submenu.offsetTop - under}px`;
            }
            // The opened entries may have pushed the menu off the screen.
            const overflow = menuEl.getBoundingClientRect().bottom - window.innerHeight + 10;
            if (overflow > 0) menuEl.style.top = `${Math.max(10, menuEl.offsetTop - overflow)}px`;
        });
    });
    
    positionAndShowMenu(e, menuEl);
}

function showProjectContextMenu(e, projectName) {
    const menuEl = getContextMenuElement();
    
    if (projectName === 'Inbox') {
        menuEl.innerHTML = `
            <li class="context-menu-item" data-action="open">
                <span class="menu-label">
                    <i class="fa-solid fa-inbox" style="color:var(--accent);"></i> Open Inbox
                </span>
            </li>
            <li class="context-menu-item" data-action="add-task">
                <span class="menu-label">
                    <i class="fa-solid fa-plus"></i> Add Task
                </span>
            </li>
        `;
    } else {
        menuEl.innerHTML = `
            <li class="context-menu-item" data-action="open">
                <span class="menu-label">
                    <i class="fa-solid fa-folder-open" style="color:var(--accent);"></i> Open Project
                </span>
            </li>
            <li class="context-menu-item" data-action="add-task">
                <span class="menu-label">
                    <i class="fa-solid fa-plus"></i> Add Task
                </span>
            </li>
            <li class="context-menu-item" data-action="add-section">
                <span class="menu-label">
                    <i class="fa-solid fa-circle-plus"></i> Add Section
                </span>
            </li>
            <div class="context-menu-divider"></div>
            <li class="context-menu-item" data-action="delete">
                <span class="menu-label" style="color: var(--war-text);">
                    <i class="fa-regular fa-trash-can"></i> Delete Project
                </span>
            </li>
        `;
    }
    
    bindMenuActions(menuEl, {
        'open': () => projectName === 'Inbox' ? switchView('inbox') : switchView('project', projectName),
        'add-task': () => openAddTaskModalForSection(projectName, 'Default'),
        'add-section': () => triggerAddSection(projectName),
        'delete': () => triggerDeleteProject(projectName),
    });
    
    positionAndShowMenu(e, menuEl);
}

// Android starts the browser's drag of a row in the same hold that opens its menu. So a finger
// gets the menu only, and a mouse still drags. The Priority Matrix has a drag of its own for it.
function keepHoldForMenu() {
    let held = null;
    const letGo = () => {
        if (held) held.draggable = true;
        held = null;
    };
    document.addEventListener('touchstart', (e) => {
        letGo();
        held = e.target.closest('.task-item[draggable="true"]');
        if (held) held.draggable = false;
    }, { capture: true, passive: true });
    document.addEventListener('touchend', letGo);
    document.addEventListener('touchcancel', letGo);
}

function setupContextMenu() {
    keepHoldForMenu();
    document.addEventListener('contextmenu', (e) => {
        const taskItem = e.target.closest('.task-item');
        const projectItem = e.target.closest('.project-item');
        const inboxItem = e.target.closest('#nav-inbox');

        if (taskItem) {
            e.preventDefault();
            showTaskContextMenu(e, taskItem.dataset.taskId);
        } else if (projectItem) {
            e.preventDefault();
            showProjectContextMenu(e, projectItem.dataset.project);
        } else if (inboxItem) {
            e.preventDefault();
            showProjectContextMenu(e, 'Inbox');
        } else {
            hideContextMenu();
        }
    });

    document.addEventListener('click', (e) => {
        const menuItem = e.target.closest('.context-menu-item');
        if (!e.target.closest('#custom-context-menu') || (menuItem && !menuItem.querySelector('.context-menu-submenu'))) {
            hideContextMenu();
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            // What is under the menu stays open.
            if (overlays.at(-1)?.name === 'menu') e.preventDefault();
            hideContextMenu();
        }
    });
}
