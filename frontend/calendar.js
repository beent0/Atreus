// The Calendar view.
// Shares the globals of app.js and the other scripts.

let calendarCurrentDate = new Date();
let calendarSelectedDate = null; // the day listed under the grid on a phone

// The day a task's hard deadline falls on, if it has one.
function deadlineDay(task) {
    if (!task.is_deadline && !task.deadline) return null;
    return /^\d{4}-\d{2}-\d{2}/.exec(task.deadline || '')?.[0] || task.due_date;
}

// The chips a day cell has room for; a day with more shows one and how many are left.
const CAL_CHIPS = 2;
let calendarExpandedDate = null; // the day showing all of its tasks

function renderCalendar() {
    const gridEl = document.getElementById('calendar-grid-days');
    gridEl.innerHTML = '';
    
    const year = calendarCurrentDate.getFullYear();
    const month = calendarCurrentDate.getMonth();
    
    document.getElementById('cal-month-year').textContent = calendarCurrentDate.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
    
    // Update weekday headers based on start week setting
    const headerEl = document.querySelector('.calendar-grid-header');
    const isMondayStart = (state.settings && state.settings.week_start) === 'monday';
    if (headerEl) {
        const names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
        names.splice(isMondayStart ? 6 : 0, 0, 'Sun');
        // Large text has room for one letter of each
        const shown = name => document.body.classList.contains('big-text') ? name[0] : name;
        headerEl.replaceChildren(...names.map(name => buildElement('div', '', shown(name))));
    }
    
    const monthPrefix = `${year}-${String(month + 1).padStart(2, '0')}`;
    if (!calendarSelectedDate || !calendarSelectedDate.startsWith(monthPrefix)) {
        const today = getTodayISO();
        calendarSelectedDate = today.startsWith(monthPrefix) ? today : `${monthPrefix}-01`;
    }
    
    // First day of month
    const firstDay = new Date(year, month, 1).getDay();
    // Total days in month
    const totalDays = new Date(year, month + 1, 0).getDate();
    
    // Fill empty cells before first day
    const emptyCells = isMondayStart ? (firstDay + 6) % 7 : firstDay;
    for (let i = 0; i < emptyCells; i++) {
        const cell = document.createElement('div');
        cell.className = 'calendar-day empty';
        gridEl.appendChild(cell);
    }
    
    // Fill day cells
    for (let day = 1; day <= totalDays; day++) {
        const cell = document.createElement('div');
        cell.className = 'calendar-day';
        
        const dateStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
        
        if (dateStr === getTodayISO()) {
            cell.classList.add('today');
        }
        
        cell.dataset.date = dateStr;
        cell.classList.toggle('selected', dateStr === calendarSelectedDate);
        
        cell.innerHTML = `
            <button type="button" class="day-number">${day}</button>
            <div class="day-tasks"></div>
        `;
        
        // Find tasks due on this date
        const dayTasks = state.tasks.filter(t => t.due_date === dateStr);
        const tasksBox = cell.querySelector('.day-tasks');
        
        // The keyboard's way to the day: its press reaches the cell's click below.
        const dayButton = cell.querySelector('.day-number');
        const date = new Date(year, month, day).toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
        dayButton.setAttribute('aria-label', `${date}, ${dayTasks.length || 'no'} ${dayTasks.length === 1 ? 'task' : 'tasks'}`);
        if (isPhone()) dayButton.setAttribute('aria-pressed', String(dateStr === calendarSelectedDate));
        
        // Side by side, so that both fit under the number on a phone
        const marks = buildElement('div', 'cal-day-marks');
        cell.appendChild(marks);
        if (dayTasks.length > 0) {
            const count = document.createElement('span');
            count.className = 'cal-day-count';
            count.textContent = dayTasks.length;
            count.setAttribute('aria-hidden', 'true'); // the day's button says it
            marks.appendChild(count);
        }
        if (state.tasks.some(t => !t.completed && deadlineDay(t) === dateStr)) {
            const mark = document.createElement('span');
            mark.className = 'cal-day-deadline';
            mark.setAttribute('role', 'img');
            mark.setAttribute('aria-label', 'Deadline');
            marks.appendChild(mark);
        }
        
        const expanded = dateStr === calendarExpandedDate;
        const capped = dayTasks.length > CAL_CHIPS && !expanded;
        // Open tasks first, so completed ones are hidden before them
        const shown = [...dayTasks].sort((a, b) => a.completed - b.completed)
            .slice(0, capped ? CAL_CHIPS - 1 : undefined);
        shown.forEach(task => {
            const dot = document.createElement('button');
            dot.type = 'button';
            dot.className = `cal-task-dot ${task.completed ? 'completed' : ''}`;
            dot.dataset.priority = task.priority;
            dot.dataset.taskId = task.id;
            dot.textContent = task.title;
            
            // Enable calendar task dragging
            dot.draggable = true;
            dot.addEventListener('dragstart', (e) => {
                e.stopPropagation(); // prevent clicking/dragging parent cell
                e.dataTransfer.setData('text/plain', task.id);
                e.dataTransfer.setData('source-project', task.project);
                e.dataTransfer.setData('source-view', 'calendar');
                dot.classList.add('dragging');
            });
            dot.addEventListener('dragend', () => {
                dot.classList.remove('dragging');
            });
            
            dot.onclick = (e) => {
                e.stopPropagation();
                openEditTaskModal(task.id);
            };
            
            tasksBox.appendChild(dot);
        });
        
        if (dayTasks.length > CAL_CHIPS) {
            const more = document.createElement('button');
            more.type = 'button';
            more.className = 'cal-more';
            more.textContent = capped ? `+${dayTasks.length - shown.length} more` : 'Show less';
            more.onclick = (e) => {
                e.stopPropagation();
                calendarExpandedDate = capped ? dateStr : null;
                renderCalendar();
                gridEl.querySelector(`[data-date="${dateStr}"] .cal-more`)?.focus();
            };
            tasksBox.appendChild(more);
        }
        
        // Register drop zone for calendar day cell
        cell.addEventListener('dragover', (e) => {
            e.preventDefault();
            cell.classList.add('drag-over');
        });
        
        cell.addEventListener('dragleave', () => {
            cell.classList.remove('drag-over');
        });
        
        cell.addEventListener('drop', async (e) => {
            e.preventDefault();
            cell.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = state.tasks.find(t => t.id === taskId);
            if (task) await moveTask(task, { due_date: dateStr });
        });
        
        // A click adds a task on that day; on a phone it lists the day's tasks.
        cell.onclick = () => {
            if (!isPhone()) {
                openAddTaskModal(dateStr);
                return;
            }
            calendarSelectedDate = dateStr;
            keepFocus(renderCalendar);
        };
        
        gridEl.appendChild(cell);
    }
    
    renderCalendarDayPanel();
}

function renderCalendarDayPanel() {
    const flowEl = document.getElementById('cal-day-tasks');
    flowEl.innerHTML = '';
    // CSS hides the panel on wider screens, so leave it empty there.
    if (!isPhone()) return;
    
    const date = calendarSelectedDate;
    document.getElementById('cal-day-title').textContent = new Date(`${date}T00:00`)
        .toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
    document.getElementById('cal-day-add').onclick = () => openAddTaskModal(date);
    
    // A deadline can fall after the day its task is due; the marked day lists it too.
    const tasks = state.tasks.filter(t => t.due_date === date || (!t.completed && deadlineDay(t) === date));
    if (tasks.length === 0) {
        flowEl.innerHTML = '<div class="input-tip">No tasks on this day</div>';
    } else {
        renderTasksListIntoFlow(tasks, flowEl, date);
    }
}

// ----------------- FILTERS & TAGS -----------------
