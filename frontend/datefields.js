// Date and time fields that read dd/mm and a 24h clock whatever the browser's language (#27).
// The native input stays and holds the ISO value the app reads; a text box shows it, and a
// button still opens the native picker.

// '' for nothing typed, null for what is no date. A missing year is this one.
function parseDateText(text) {
    const typed = text.trim();
    if (!typed) return '';
    const parts = typed.match(/^(\d{1,2})[/.\- ](\d{1,2})(?:[/.\- ](\d{2}|\d{4}))?$/)
        || typed.match(/^(\d{2})(\d{2})(\d{4}|\d{2})?$/);
    if (!parts) return null;
    const [, day, month, year] = parts;
    const full = !year ? new Date().getFullYear() : year.length === 2 ? 2000 + Number(year) : Number(year);
    const date = new Date(full, month - 1, day);
    if (date.getMonth() !== month - 1 || date.getDate() !== Number(day)) return null;
    return `${full}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

function parseTimeText(text) {
    const typed = text.trim();
    if (!typed) return '';
    const parts = typed.match(/^(\d{1,2})(?:[:h. ]?(\d{2}))?h?$/i);
    if (!parts) return null;
    const [, hours, minutes = '00'] = parts;
    if (Number(hours) > 23 || Number(minutes) > 59) return null;
    return `${hours.padStart(2, '0')}:${minutes}`;
}

function enhanceDateField(input) {
    const isTime = input.type === 'time';
    const label = document.querySelector(`label[for="${input.id}"]`);
    const name = input.getAttribute('aria-label') || label?.textContent.trim() || (isTime ? 'Time' : 'Date');
    const wrap = document.createElement('div');
    wrap.className = 'date-field';
    const text = document.createElement('input');
    text.type = 'text';
    text.className = 'form-control';
    text.inputMode = 'numeric';
    text.autocomplete = 'off';
    text.placeholder = isTime ? 'hh:mm' : 'dd/mm/yyyy';
    text.setAttribute('aria-label', name);
    const pick = document.createElement('button');
    pick.type = 'button';
    pick.className = 'btn-icon date-pick';
    pick.setAttribute('aria-label', `Pick ${name}`);
    pick.innerHTML = `<i class="fa-regular ${isTime ? 'fa-clock' : 'fa-calendar'}"></i>`;
    input.before(wrap);
    wrap.append(text, pick, input);
    input.classList.add('date-native');
    input.tabIndex = -1;
    input.setAttribute('aria-hidden', 'true');

    const show = () => {
        const value = input.value;
        text.value = isTime ? value : value.split('-').reverse().join('/');
        text.setCustomValidity('');
    };
    // The app sets values without any event, so the text follows the property itself
    const native = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
    Object.defineProperty(input, 'value', {
        get() { return native.get.call(this); },
        set(value) { native.set.call(this, value); show(); },
    });
    input.addEventListener('input', show);
    input.addEventListener('change', show);
    input.form?.addEventListener('reset', () => setTimeout(show));

    text.addEventListener('change', () => {
        const value = (isTime ? parseTimeText : parseDateText)(text.value);
        if (value === null) {
            text.setCustomValidity(isTime ? 'Type the time as hh:mm, on a 24h clock' : 'Type the date as dd/mm/yyyy');
            text.reportValidity();
            return;
        }
        input.value = value;
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new Event('change', { bubbles: true }));
    });
    // A refused value in a folded section would block the save unseen
    text.addEventListener('invalid', () => text.closest('details')?.setAttribute('open', ''));
    pick.addEventListener('click', () => {
        try {
            input.showPicker();
        } catch {
            text.focus(); // no picker here: it can still be typed
        }
    });
    label?.addEventListener('click', (click) => { click.preventDefault(); text.focus(); });
    show();
}

document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('input[type="date"], input[type="time"]').forEach(enhanceDateField);
});
