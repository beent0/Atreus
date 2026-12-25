// The open tasks as the server last sent them, kept on this device for when it cannot be reached
// (#333). One copy for each server address. It is only ever shown: nothing is sent from it.

const OFFLINE_DB = 'atreus-offline';
const COPY_STORE = 'copy';

let offlineDb = null;
let copyForgotten = false; // the page is leaving the server: no answer still on its way is kept

function openOfflineDb() {
    offlineDb ||= new Promise((resolve, reject) => {
        const request = indexedDB.open(OFFLINE_DB, 1);
        request.onupgradeneeded = () => request.result.createObjectStore(COPY_STORE);
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
    return offlineDb;
}

// Runs `act` on the store and answers with its result, once the transaction is complete.
async function inCopyStore(mode, act) {
    const db = await openOfflineDb();
    return new Promise((resolve, reject) => {
        const transaction = db.transaction(COPY_STORE, mode);
        const request = act(transaction.objectStore(COPY_STORE));
        transaction.oncomplete = () => resolve(request.result);
        transaction.onabort = () => reject(transaction.error);
    });
}

// A device that cannot keep the copy still shows the server's tasks, so no failure goes further.
async function keepCopy(server, copy) {
    if (copyForgotten) return;
    try {
        await inCopyStore('readwrite', store => store.put(copy, server));
    } catch (err) {
        console.error("Could not keep a copy of the tasks:", err);
    }
}

async function readCopy(server) {
    try {
        return await inCopyStore('readonly', store => store.get(server));
    } catch (err) {
        console.error("Could not read the copy of the tasks:", err);
        return undefined;
    }
}

// On leaving a server: every address's copy goes.
async function forgetCopies() {
    copyForgotten = true;
    try {
        await inCopyStore('readwrite', store => store.clear());
    } catch (err) {
        console.error("Could not delete the copy of the tasks:", err);
    }
}
