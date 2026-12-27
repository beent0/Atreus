// The Priority Matrix, and dragging its cards by touch.
// Shares the globals of app.js and the other scripts.

function isUrgent(task, today) {
    const labels = task.labels || [];
    if (labels.includes('urgent')) return true;
    if (labels.includes('not-urgent')) return false;
    if (!task.due_date) return false;
    return task.due_date <= today;
}

// A new due date for a task whose deadline, if any, stays where it is.
function dueDateChange(task, due_date) {
    const change = { due_date };
    // A deadline without a day of its own takes the due date's, so pin the old one.
    const hasDeadline = task.is_deadline || task.deadline;
    // A recurring task's time-only deadline belongs to whichever day it is due.
    if (hasDeadline && task.due_date && due_date !== task.due_date && !task.recurring && !(task.deadline || '').includes('-')) {
        change.deadline = [task.due_date, task.deadline || task.due_time].filter(Boolean).join(' ');
    }
    return change;
}

const MATRIX_BOXES = { q1: 'Do', q2: 'Plan', q3: 'Delegate', q4: 'Drop' };

// The box a task is listed in: important means priority 1 or 2.
function quadrantOf(task, today) {
    const important = task.priority === 1 || task.priority === 2;
    if (isUrgent(task, today)) return important ? 'q1' : 'q3';
    return important ? 'q2' : 'q4';
}

// What a drop on a quadrant changes: only what its meaning asks for, never a lower priority.
function matrixMove(task, quadrant) {
    const important = quadrant === 'q1' || quadrant === 'q2';
    const urgent = quadrant === 'q1' || quadrant === 'q3';
    const today = getTodayISO();
    const updates = {};
    if (!important && task.priority <= 2) return { blocked: true };
    if (important && task.priority > 2) updates.priority = 2;
    if (urgent !== isUrgent(task, today)) {
        const opposite = urgent ? 'not-urgent' : 'urgent';
        const labels = (task.labels || []).filter(l => l !== opposite);
        if (labels.length !== (task.labels || []).length) updates.labels = labels;
        if (urgent !== isUrgent({ ...task, labels }, today)) {
            Object.assign(updates, dueDateChange(task, urgent ? today : getTomorrowISO()));
        }
    }
    return { updates };
}

function describeMove(task, updates) {
    const parts = [];
    if (updates.priority) parts.push(`priority ${updates.priority}`);
    if (updates.due_date) parts.push(`due ${formatDateFriendly(updates.due_date)}`);
    if (updates.labels) {
        parts.push(...task.labels.filter(l => !updates.labels.includes(l)).map(l => `@${l} removed`));
    }
    return `Changed \u201c${task.title}\u201d: ${parts.join(', ')}`;
}

function moveToQuadrant(task, quadrant) {
    const { blocked, updates } = matrixMove(task, quadrant);
    if (blocked) {
        commitPending(); // its Undo would be written over
        showToast(`\u201c${task.title}\u201d stays priority ${task.priority}. Lower it in the task to move it there.`);
    } else if (Object.keys(updates).length) {
        applyTaskChanges([{ id: task.id, updates }], () => describeMove(task, updates));
    }
}

// The phone's 2x2, upright or turned; styles.css uses the same query.
const MATRIX_PHONE = '(max-width: 576px), (max-height: 500px) and (pointer: coarse)';

const openedBox = () => document.querySelector('#view-matrix .matrix-quadrant.expanded');

function openMatrixBox(box) {
    box.classList.add('expanded');
    document.getElementById('view-matrix').classList.add('box-open');
    openOverlay('matrix-box', closeMatrixBox);
    document.getElementById('view-viewport').scrollTop = 0;
    box.querySelector('.quadrant-close').focus({ preventScroll: true });
}

function closeMatrixBox() {
    const box = openedBox();
    if (!box) return;
    const hadFocus = box.contains(document.activeElement);
    box.classList.remove('expanded');
    document.getElementById('view-matrix').classList.remove('box-open');
    if (hadFocus) box.querySelector('.quadrant-open').focus({ preventScroll: true });
    closeOverlay('matrix-box');
}

function setupMatrixBoxes() {
    document.querySelectorAll('#view-matrix .matrix-quadrant').forEach(box => {
        box.querySelector('.quadrant-open').onclick = () => openMatrixBox(box);
        box.querySelector('.quadrant-close').onclick = closeMatrixBox;
    });
    window.matchMedia(MATRIX_PHONE).addEventListener('change', (e) => {
        if (!e.matches) closeMatrixBox(); // a wide screen shows all four
    });
    // Captured, so that what was on top when the key went down is what it closes.
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && overlays.at(-1)?.name === 'matrix-box') {
            e.preventDefault();
            closeMatrixBox();
        }
    }, true);
}

// ----------------- Long press and drag -----------------
// Touch screens drag by holding a task: a swipe still scrolls, and a tap still edits or ticks.
const LONG_PRESS_MS = 450; // ahead of the browser's own long press
const PRESS_SLOP_PX = 10;  // further than this before then is a swipe
let touchDrag = null;      // {taskId, card, x, y, timer, ghost, moved, over}
let liftedCard = null;     // held long enough: letting go of it is no tap, even once cancelled

function setupTouchDrag(card, taskId) {
    card.addEventListener('touchstart', (e) => {
        cancelTouchDrag();
        liftedCard = null;
        // An opened box has nowhere to drag to, and the buttons keep their own presses.
        if (e.touches.length !== 1 || openedBox() || e.target.closest('button')) return;
        card.draggable = false; // or the browser starts a drag of its own
        const { clientX: x, clientY: y } = e.touches[0];
        touchDrag = { taskId, card, x, y, timer: setTimeout(liftTask, LONG_PRESS_MS) };
    }, { passive: true });
    // On the card itself: a redraw takes it off the page, and its touches go nowhere else.
    card.addEventListener('touchmove', moveTouchDrag, { passive: false });
    card.addEventListener('touchend', dropTouchDrag);
    card.addEventListener('touchcancel', () => {
        liftedCard = null;
        cancelTouchDrag();
    });
}

function liftTask() {
    clearTimeout(touchDrag.timer);
    const { card, x, y } = touchDrag;
    liftedCard = card;
    card.classList.add('dragging');
    const ghost = document.createElement('div');
    ghost.className = 'matrix-ghost';
    ghost.setAttribute('aria-hidden', 'true');
    ghost.textContent = card.querySelector('.task-title').textContent.trim();
    document.body.append(ghost);
    touchDrag.ghost = ghost;
    placeGhost(x, y);
}

// Above the finger, which would hide it.
function placeGhost(x, y) {
    const { ghost } = touchDrag;
    const left = Math.min(Math.max(x - ghost.offsetWidth / 2, 8), window.innerWidth - ghost.offsetWidth - 8);
    ghost.style.left = `${left}px`;
    ghost.style.top = `${y - ghost.offsetHeight - 24}px`;
}

function moveTouchDrag(e) {
    if (!touchDrag) return;
    const { clientX: x, clientY: y } = e.touches[0];
    const far = Math.hypot(x - touchDrag.x, y - touchDrag.y) > PRESS_SLOP_PX;
    if (!touchDrag.ghost) {
        if (far) cancelTouchDrag();
        return;
    }
    e.preventDefault(); // or the box scrolls under the finger
    touchDrag.moved = touchDrag.moved || far;
    placeGhost(x, y);
    const over = document.elementFromPoint(x, y)?.closest('#view-matrix .matrix-quadrant') || null;
    if (over === touchDrag.over) return;
    touchDrag.over?.classList.remove('drag-over');
    over?.classList.add('drag-over');
    touchDrag.over = over;
}

function dropTouchDrag(e) {
    const lifted = liftedCard === e.currentTarget;
    if (lifted) e.preventDefault(); // no click follows
    liftedCard = null;
    const drag = touchDrag;
    cancelTouchDrag();
    if (!lifted || !drag) return;
    const task = state.tasks.find(t => t.id === drag.taskId);
    if (!task) return;
    const { clientX, clientY } = e.changedTouches[0];
    // Held and let go where it was: the menu, as a long press gives elsewhere.
    if (!drag.moved) showTaskContextMenu({ type: 'contextmenu', clientX, clientY }, task.id);
    else if (drag.over && !drag.over.contains(drag.card)) moveToQuadrant(task, drag.over.dataset.quadrant);
}

function cancelTouchDrag() {
    if (!touchDrag) return;
    const { card, timer, ghost, over } = touchDrag;
    clearTimeout(timer);
    ghost?.remove();
    over?.classList.remove('drag-over');
    card.classList.remove('dragging');
    card.draggable = true;
    touchDrag = null;
}

function setupTouchDragCancels() {
    // Captured, ahead of the menu's and the dialogs' own handlers.
    document.addEventListener('contextmenu', (e) => {
        if (!touchDrag && !liftedCard) return;
        e.preventDefault();
        e.stopPropagation();
        if (touchDrag && !touchDrag.ghost) liftTask(); // a phone set to a short long press
    }, true);
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape' || !touchDrag?.ghost) return;
        e.preventDefault();
        e.stopPropagation();
        cancelTouchDrag();
    }, true);
    document.addEventListener('touchstart', (e) => {
        if (e.touches.length > 1) cancelTouchDrag();
    }, { capture: true, passive: true });
}

function renderPriorityMatrix() {
    cancelTouchDrag(); // the row being dragged is about to be replaced
    const todayStr = getTodayISO();
    
    // Filter active (uncompleted) tasks
    const activeTasks = state.tasks.filter(t => !t.completed);
    
    const boxes = { q1: [], q2: [], q3: [], q4: [] };
    activeTasks.forEach(task => boxes[quadrantOf(task, todayStr)].push(task));
    
    // Sort each quadrant by due date, then by deadline
    const sortMatrixTasks = (arr) => {
        return arr.sort((a, b) => {
            const aDate = a.due_date || '9999-99-99';
            const bDate = b.due_date || '9999-99-99';
            if (aDate !== bDate) return aDate.localeCompare(bDate);
            
            const aDead = a.deadline || '99:99';
            const bDead = b.deadline || '99:99';
            return aDead.localeCompare(bDead);
        });
    };
    
    const quadrants = {
        'quadrant-q1-tasks': sortMatrixTasks(boxes.q1),
        'quadrant-q2-tasks': sortMatrixTasks(boxes.q2),
        'quadrant-q3-tasks': sortMatrixTasks(boxes.q3),
        'quadrant-q4-tasks': sortMatrixTasks(boxes.q4)
    };
    
    // Render each flow
    Object.keys(quadrants).forEach(flowId => {
        const flowEl = document.getElementById(flowId);
        if (!flowEl) return;
        const scrolled = flowEl.scrollTop; // on a phone each box scrolls on its own
        flowEl.innerHTML = '';
        
        const tasksList = quadrants[flowId];
        
        if (tasksList.length === 0) {
            flowEl.innerHTML = `<div style="text-align:center; padding:16px; color:var(--text-muted); font-size:12px; font-style:italic;">No tasks in this quadrant</div>`;
            return;
        }
        
        tasksList.forEach(task => {
            const card = document.createElement('div');
            const prioColor = task.priority === 1 ? 'var(--prio-1)' : 
                             task.priority === 2 ? 'var(--prio-2)' : 
                             task.priority === 3 ? 'var(--prio-3)' : 'var(--prio-4)';
                             
            card.className = `task-item matrix-task ${task.completed ? 'completed' : ''} ${task.deadline ? 'deadline-task' : ''}`;
            card.dataset.taskId = task.id;
            card.style.setProperty('--prio-color', prioColor);
                        
            // Enable dragging
            card.draggable = true;
            card.addEventListener('dragstart', (e) => {
                e.dataTransfer.setData('text/plain', task.id);
                e.dataTransfer.setData('source-project', task.project);
                e.dataTransfer.setData('source-view', 'matrix');
                card.classList.add('dragging');
            });
            card.addEventListener('dragend', () => {
                card.classList.remove('dragging');
            });
            
            // Build task date tag
            let tagsHtml = '';
            if (task.due_date || task.due_time) {
                const dateStr = task.due_date ? formatDateFriendly(task.due_date) : '';
                const timeStr = task.due_time ? task.due_time : '';
                const displayDate = [dateStr, timeStr].filter(Boolean).join(' ');
                const isLate = task.due_date && isOverdue(task.due_date) && !task.completed;
                tagsHtml += `
                    <span class="task-tag date-tag ${isLate ? 'overdue' : ''}">
                        <i class="fa-regular fa-clock"></i> ${escapeHtml(displayDate)}
                    </span>
                `;
            }
            tagsHtml += othersTag(task) + deadlineTag(task) + durationTag(task);
            // A phone's box has no chips, so the title itself says it.
            const moment = deadlineMoment(task);
            const late = isOverdue(task.due_date) || (moment && moment < new Date());
            const lateMark = late
                ? '<i class="fa-solid fa-circle-exclamation overdue-mark" role="img" aria-label="Overdue" title="Overdue"></i> '
                : '';
            
            card.innerHTML = `
                <div class="task-checkbox-container">
                    <button class="task-checkbox">
                        <i class="fa-solid fa-check"></i>
                    </button>
                </div>
                <div class="task-details" style="flex-grow:1;">
                    <div class="task-title">${lateMark}${escapeHtml(task.title)}</div>
                    <div class="task-meta" style="margin-top:4px; display:flex; flex-wrap:wrap; gap:4px;">
                        ${projectTag(task)}
                        ${tagsHtml}
                    </div>
                </div>
            `;
            
            bindTaskItem(card, task);
            setupTouchDrag(card, task.id);
            flowEl.appendChild(card);
        });
        flowEl.scrollTop = scrolled;
    });
}



// ----------------- BACKUPS RENDER -----------------
