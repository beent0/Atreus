// Escaping text for HTML, and calendar dates in the user's timezone.
// Shares the globals of app.js and the other scripts.

// ================= HTML HELPERS =================
// Data put into an HTML string goes through this, in element text and in quoted attributes.
function escapeHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, c =>
        ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
}

// Escapes first, so the only tags in the result are the ones added here.
function renderAssistantMarkdown(text) {
    return escapeHtml(text)
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/`(.*?)`/g, '<code>$1</code>')
        .replace(/\n/g, '<br>');
}

// ================= DATE HELPERS =================
// Task dates are calendar dates in the user's timezone; toISOString() would give the UTC ones.
// The one phone breakpoint; styles.css uses the same width.
function isPhone() {
    return window.matchMedia('(max-width: 576px)').matches;
}

function toLocalISO(d) {
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${d.getFullYear()}-${month}-${day}`;
}

function addDaysISO(days) {
    const d = new Date();
    d.setDate(d.getDate() + days);
    return toLocalISO(d);
}

function getTodayISO() {
    return addDaysISO(0);
}

function getTomorrowISO() {
    return addDaysISO(1);
}

// The local moment a deadline falls due, or null if it has no day.
function deadlineMoment({ deadline, due_date, due_time }) {
    if (deadline && deadline.includes('-')) {
        // A bare date would be read as UTC midnight.
        return new Date(deadline.includes(' ') ? deadline.replace(' ', 'T') : `${deadline}T00:00`);
    }
    const time = deadline || due_time;
    return due_date && time ? new Date(`${due_date}T${time}`) : null;
}

function formatDateDMY(dateStr) {
    if (!dateStr) return '';
    const parts = dateStr.split('-');
    if (parts.length === 3) {
        const y = parts[0].substring(2);
        const m = parts[1];
        const d = parts[2];
        return `${d}/${m}/${y}`;
    }
    return dateStr;
}

function formatDeadlineDMY(deadlineStr) {
    if (!deadlineStr) return '';
    const [datePart, timePart] = deadlineStr.split(' ');
    if (!datePart.includes('-')) return deadlineStr; // a time alone
    return [formatDateDMY(datePart), timePart].filter(Boolean).join(' ');
}

function formatDateTimeDMY(d) {
    if (!d || isNaN(d.getTime())) return '';
    const day = String(d.getDate()).padStart(2, '0');
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const year = String(d.getFullYear()).substring(2);
    const hours = String(d.getHours()).padStart(2, '0');
    const minutes = String(d.getMinutes()).padStart(2, '0');
    return `${day}/${month}/${year} ${hours}:${minutes}`;
}

function formatDateFriendly(dateStr) {
    if (!dateStr) return '';
    const today = getTodayISO();
    const tomorrow = getTomorrowISO();
    
    if (dateStr === today) return 'Today';
    if (dateStr === tomorrow) return 'Tomorrow';
    
    return formatDateDMY(dateStr);
}

function isOverdue(dateStr) {
    if (!dateStr) return false;
    return dateStr < getTodayISO();
}
