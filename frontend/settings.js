// The Settings form, and the list of backups with Restore.
// Shares the globals of app.js and the other scripts.

function populateSettingsForm() {
    document.getElementById('setting-server-url').value = isOnDevice() ? '' : SERVER_URL;
    document.getElementById('setting-home').value = isOnDevice() ? 'phone' : 'server';
    showHomeSettings();
    forgetSettingsEdits();
    populateServerSettings();
}

// The form then takes the server's values, over what was typed into it.
function forgetSettingsEdits() {
    for (const field of document.querySelectorAll('#settings-form .form-control')) delete field.dataset.read;
}

// Settings are read while the form is open too: a field the user has changed is left as it is.
function fillSetting(id, value) {
    const field = document.getElementById(id);
    if (field.dataset.read !== undefined && field.value !== field.dataset.read) return;
    field.value = value;
    field.dataset.read = field.value; // as the field holds it
}

// Those kept on the server; its address is this device's own.
function populateServerSettings() {
    // Until they are read there is nothing of the user's to change, only defaults.
    document.getElementById('settings-not-read').hidden = state.settingsLoaded;
    for (const field of document.querySelectorAll('#settings-form .form-control:not(#setting-server-url, #setting-home)')) {
        field.disabled = !state.settingsLoaded;
    }
    if (state.settings) {
        fillSetting('setting-vault-path', state.settings.obsidian_vault_path || '');
        const ollamaUrl = document.getElementById('setting-ollama-url');
        fillSetting('setting-ollama-url', state.settings.ollama_url || (isOnDevice() ? '' : 'http://localhost:11434'));
        ollamaUrl.readOnly = Boolean(state.settings.ollama_url_locked);
        document.getElementById('setting-ollama-url-tip').textContent = ollamaUrl.readOnly
            ? 'Set on the server. To change it here, require signing in and leave OLLAMA_URL unset.'
            : isOnDevice() ? 'Optional. The assistant needs Ollama on a computer in your network, and sends it your tasks. Empty: no assistant.'
            : 'Ollama must be running there. In Docker, localhost is the container: use http://host.docker.internal:11434 for Ollama on the same machine.';
        document.getElementById('setting-vault-path').readOnly = Boolean(state.settings.vault_path_locked);
        document.getElementById('setting-vault-path-tip').textContent = state.settings.vault_path_locked
            ? 'Set on the server by OBSIDIAN_VAULT_PATH. In Docker, this is ./data/vault beside docker-compose.yml.'
            : 'The folder that holds your project .md files. Leave empty for ObsidianVault in the app\'s own folder.';
        fillSetting('setting-ollama-model', state.settings.ollama_model || 'llama3');
        fillSetting('setting-week-start', state.settings.week_start || 'monday');
        fillSetting('setting-task-sort', state.settings.task_sort_order || 'priority_then_due');
        fillSetting('setting-carry-over', state.settings.carry_over_overdue !== undefined ? String(state.settings.carry_over_overdue) : 'true');
        fillSetting('setting-archive-behavior', state.settings.auto_archive_completed !== undefined ? String(state.settings.auto_archive_completed) : 'true');
        fillSetting('setting-ai-instructions', state.settings.ai_custom_instructions || '');
    }
}

function renderBackups() {
    const listEl = document.getElementById('backup-list-rows');
    listEl.innerHTML = '';
    
    if (state.backups.length === 0) {
        listEl.innerHTML = '<tr><td colspan="4" style="text-align:center;" class="input-tip">No ZIP archives generated yet.</td></tr>';
        return;
    }
    
    state.backups.forEach(b => {
        const tr = document.createElement('tr');
        const timeFormatted = formatDateTimeDMY(new Date(b.created_at));
        
        tr.innerHTML = `
            <td><strong>${timeFormatted}</strong></td>
            <td><code style="color:var(--accent); font-weight:600;">${escapeHtml(b.filename)}</code>${b.left_out?.length
                ? `<div>Not complete. Left out: ${escapeHtml(b.left_out.join(', '))}</div>` : ''}</td>
            <td>${escapeHtml(b.size_kb)} KB</td>
            <td>
                <button class="btn btn-secondary-sm" aria-label="Restore Vault from ${timeFormatted}">
                    <i class="fa-solid fa-rotate-left"></i> Restore Vault
                </button>
                ${isOnDevice() ? `<button class="btn btn-secondary-sm" data-save-copy aria-label="Save a copy of ${timeFormatted}">
                    <i class="fa-solid fa-download" aria-hidden="true"></i> Save a copy
                </button>` : ''}
            </td>
        `;
        tr.querySelector('button').onclick = () => triggerRestoreBackup(b.filename);
        const copy = tr.querySelector('[data-save-copy]');
        if (copy) copy.onclick = () => saveBackupCopy(b.filename);
        listEl.appendChild(tr);
    });
}

async function triggerRestoreBackup(filename) {
    if (!confirm(`CRITICAL WARNING: This will replace all the notes in your vault with the contents of "${filename}". Your vault as it is now is saved first, as a pre_restore backup you can restore. Settings and templates stay as they are. Proceed?`)) return;
    
    showSyncBanner();
    await finishDeletions();
    let sent = false;
    try {
        await fetch(`${API_BASE}/backups`);
        sent = true;
        const res = await fetch(`${API_BASE}/backups/restore`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ filename })
        });
        const result = await res.json();
        if (result.status === 'success') {
            alert("Restored." + (result.snapshot ? ` To go back, restore ${result.snapshot}.` : '')
                + (result.left_out.length ? ` Left out, as this drive cannot tell the name from another one: ${result.left_out.join(', ')}.` : ''));
            await syncAllData();
            await loadOlderLines();
            await fetchBackups();
        } else {
            alert("Error: " + whyRefused(result));
        }
    } catch (err) {
        console.error(err);
        alert(isOnDevice() ? 'The restore did not finish. Close Atreus, open it again and look at your tasks. If some are missing, restore the newest pre_restore backup.'
            : !sent ? "No answer from the server, so nothing was restored." : "No answer from the server, so the restore may have stopped halfway. Once it is back, restore the backup again, or the newest pre_restore backup to undo it.");
    } finally {
        hideSyncBanner();
    }
}
