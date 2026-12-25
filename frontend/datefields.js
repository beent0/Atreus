// Date and time fields that read dd/mm and a 24h clock whatever the browser's language (#27).
// The native input stays and holds the ISO value the app reads; a text box shows it, and a
// button still opens the native picker.

// '' for nothing typed, null for what is no date. A missing year is `shown`, else this one.
function parseDateText(text, shown) {
    const typed = text.trim();
    if (!typed) return '';
    // A pasted 2026-04-07 means what it says
    const iso = typed.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (iso) return parseDateText(`${iso[3]}/${iso[2]}/${iso[1]}`);
    const parts = typed.match(/^(\d{1,2})[/.\- ](\d{1,2})(?:[/.\- ](\d{2}|\d{4}))?$/)
        || typed.match(/^(\d{2})(\d{2})(\d{4}|\d{2})?$/);
    if (!parts) return null;
    const [, day, month, year] = parts;
    const full = !year ? Number(shown) || new Date().getFullYear() : year.length === 2 ? 2000 + Number(year) : Number(year);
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
    const label = document.querySelector(`label[for="${input.id || '-'}"]`);
    const name = input.getAttribute('aria-label') || label?.textContent.trim()
        || input.closest('label')?.querySelector('span')?.textContent.trim() || (isTime ? 'Time' : 'Date');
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

    // What is typed reaches the native input at once, without events: closing the form asks
    // about it, and a button never acts on the value it replaced
    const read = () => {
        // A field of one year, as in the Year, says which in `data-year`
        let value = isTime ? parseTimeText(text.value) : parseDateText(text.value, input.dataset.year);
        let refused = value === null ? (isTime ? 'Type the time as hh:mm, on a 24h clock' : 'Type the date as dd/mm/yyyy') : '';
        const [min, max] = [input.min, input.max];
        if (value && ((min && value < min) || (max && value > max))) {
            const shown = day => day.split('-').reverse().join('/');
            refused = `Choose a day from ${shown(min)} to ${shown(max)}`;
            value = null;
        }
        text.setCustomValidity(refused);
        native.set.call(input, value ?? '');
        return value !== null;
    };
    text.addEventListener('input', read);
    text.addEventListener('change', () => {
        if (!read()) return void text.reportValidity();
        show();
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new Event('change', { bubbles: true }));
    });
    // A field switched off takes its refusal with it; a folded section only hides it
    input.form?.addEventListener('change', () => setTimeout(() => {
        if (!wrap.checkVisibility() && !wrap.closest('details:not([open])')) text.setCustomValidity('');
    }));
    // The browser should point at the box that can be seen
    const demand = () => { text.required = input.required; };
    new MutationObserver(demand).observe(input, { attributeFilter: ['required'] });
    demand();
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
