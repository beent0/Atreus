// ================= CALENDAR FEED =================
// The Settings card for the private .ics address. The server makes and keeps the token.
function calendarFeedStatus(message) {
    document.getElementById('calendar-feed-status').textContent = message;
}

function showCalendarFeed(token) {
    document.getElementById('calendar-feed-on').hidden = Boolean(token);
    document.getElementById('calendar-feed-details').hidden = !token;
    document.getElementById('calendar-feed-address').value =
        token ? `${SERVER_URL || window.location.origin}/calendar/${token}.ics` : '';
}

async function loadCalendarFeed() {
    calendarFeedStatus('');
    try {
        const res = await read('/calendar-feed');
        if (!res.ok) throw new Error(`calendar feed: HTTP ${res.status}`);
        showCalendarFeed((await res.json()).token);
    } catch (err) {
        console.error("Error reading the calendar feed:", err);
        // Neither on nor off is known, so nothing is offered
        document.getElementById('calendar-feed-on').hidden = true;
        document.getElementById('calendar-feed-details').hidden = true;
        calendarFeedStatus('The calendar feed could not be read from the server.');
    }
}

async function changeCalendarFeed(method) {
    const result = await sendChange('/calendar-feed', undefined, method);
    if (result.error) return calendarFeedStatus(`The calendar feed was not changed: ${result.error}`);
    calendarFeedStatus('');
    showCalendarFeed(result.token);
}

async function copyCalendarFeed() {
    const field = document.getElementById('calendar-feed-address');
    field.select();
    // Over plain http the browser has no clipboard object, but still copies a selection
    const copied = await navigator.clipboard?.writeText(field.value).then(() => true, () => false)
        || document.execCommand('copy');
    calendarFeedStatus(copied ? 'Copied.' : 'Could not copy: select the address and copy it.');
}

document.getElementById('calendar-feed-on').onclick = () => changeCalendarFeed('POST');
document.getElementById('calendar-feed-new').onclick = () => {
    if (confirm('Make a new address? Calendars using the old one stop updating.')) changeCalendarFeed('POST');
};
document.getElementById('calendar-feed-off').onclick = () => {
    if (confirm('Turn the calendar feed off? Calendars using it stop updating.')) changeCalendarFeed('DELETE');
};
document.getElementById('calendar-feed-copy').onclick = copyCalendarFeed;
