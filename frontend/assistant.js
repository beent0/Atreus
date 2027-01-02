// The AI assistant's chat.
// Shares the globals of app.js and the other scripts.

// ================= AI ASSISTANT CHAT CONTROLLER =================
let aiMessagesHistory = [];
let aiAnswering = false; // a question waits for its answer, and the next one for both

function setupAIChatEventListeners() {
    const toggleBtn = document.getElementById('ai-chat-toggle');
    const closeBtn = document.getElementById('ai-chat-close');
    const sendBtn = document.getElementById('ai-chat-send');
    const inputField = document.getElementById('ai-chat-input');
    const panel = document.getElementById('ai-chat-panel');
    
    const close = () => {
        hideDialog('ai-chat-panel');
        closeOverlay('ai');
    };
    // A phone's is the whole screen
    const phone = window.matchMedia(MATRIX_PHONE);
    phone.addEventListener('change', () => setModal('ai-chat-panel', phone.matches));
    const toggle = () => {
        if (panel.style.display === 'none') {
            showDialog('ai-chat-panel', { modal: phone.matches });
            openOverlay('ai', close);
            inputField.focus();
        } else {
            close();
        }
    };
    toggleBtn.onclick = toggle;
    document.getElementById('header-ai-btn').onclick = toggle;
    
    closeBtn.onclick = close;
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape' || e.isComposing || overlays.at(-1)?.name !== 'ai') return;
        e.preventDefault(); // what is under the panel stays open
        close();
    });
    
    sendBtn.onclick = handleSendAIChat;
    inputField.onkeypress = (e) => {
        if (e.key === 'Enter') handleSendAIChat();
    };
    
    // Suggestion chips listeners
    document.querySelectorAll('.ai-suggest-chip').forEach(chip => {
        chip.onclick = () => {
            if (aiAnswering) return;
            const promptText = chip.dataset.prompt;
            inputField.value = promptText;
            handleSendAIChat();
        };
    });
}

async function handleSendAIChat() {
    const inputField = document.getElementById('ai-chat-input');
    const text = inputField.value.trim();
    if (!text || aiAnswering) return;
    
    const sendBtn = document.getElementById('ai-chat-send');
    aiAnswering = sendBtn.disabled = true;
    inputField.value = '';
    
    const container = document.getElementById('ai-chat-messages-container');
    
    // 1. Append User Message
    appendAIChatBubble(text, 'user');
    
    // Update history
    aiMessagesHistory.push({ role: 'user', content: text });
    
    // 2. Append Typing Loader
    const loader = appendAITypingLoader();
    container.scrollTop = container.scrollHeight;
    
    try {
        const res = await fetch(`${assistantApi()}/assistant/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ messages: aiMessagesHistory }),
            signal: AbortSignal.timeout(90000) // the server gives up on Ollama before this
        });
        const result = await res.json();
        if (!res.ok) throw new Error(whyRefused(result));
        if (typeof result.response !== 'string') throw new Error('The assistant sent no reply');
        
        // Remove Loader
        loader.remove();
        
        if (result.error) {
            aiMessagesHistory.pop(); // unanswered, so the next question does not repeat it
            appendAIError(result.response, result.error);
            container.scrollTop = container.scrollHeight;
            return;
        }
        
        // 3. Append Assistant Response
        if (result.response) appendAIChatBubble(result.response, 'system');
        
        // Update history
        const answer = { role: 'assistant', content: result.response };
        aiMessagesHistory.push(answer);
        if (result.actions?.length) appendAIActions(result.actions, answer);
        
        // Limit history size
        if (aiMessagesHistory.length > 10) {
            aiMessagesHistory = aiMessagesHistory.slice(-10);
        }
        
    } catch (err) {
        loader.remove();
        aiMessagesHistory.pop();
        appendAIError('The assistant sent no reply. Check that the server is running.', String(err.message || err));
        console.error(err);
    } finally {
        aiAnswering = sendBtn.disabled = false;
    }
    
    container.scrollTop = container.scrollHeight;
}

function appendAIChatBubble(text, sender) {
    const container = document.getElementById('ai-chat-messages-container');
    const div = document.createElement('div');
    div.className = `ai-msg ai-msg-${sender}`;
    
    div.innerHTML = renderAssistantMarkdown(text);
    container.appendChild(div);
}

// The changes the assistant proposes, made only on Apply. The history entry is told what
// became of them, so the assistant does not take a proposal for done.
function appendAIActions(actions, answer) {
    const replyText = answer.content;
    const record = outcome => { answer.content = `${replyText}\n(${outcome})`.trim(); };
    record(`Proposed, not yet applied: ${actions.map(a => a.summary).join('; ')}`);
    retireAIActions();

    const card = document.createElement('div');
    card.className = 'ai-msg ai-msg-system ai-actions';
    card.innerHTML = `<ul>${actions.map(a => `<li>${escapeHtml(a.summary)}</li>`).join('')}</ul>
        <p role="status"></p>
        <div class="ai-actions-buttons">
            <button type="button" class="btn btn-primary-sm">Apply</button>
            <button type="button" class="btn btn-secondary-sm">Dismiss</button>
        </div>`;
    const status = card.querySelector('[role="status"]');
    const buttons = card.querySelector('.ai-actions-buttons');
    const [apply, dismissAll] = buttons.children;

    card.retire = () => {
        if (apply.disabled || !buttons.isConnected) return;
        buttons.remove();
        status.textContent = 'Replaced by a newer proposal.';
        record('Replaced by a newer proposal, not applied');
    };
    dismissAll.onclick = () => {
        buttons.remove();
        status.textContent = 'Dismissed. Nothing was changed.';
        record('The user dismissed the proposed changes');
    };
    apply.onclick = async () => {
        apply.disabled = dismissAll.disabled = true;
        status.textContent = '';
        // Anything still waiting for Undo or for the server goes first, so it cannot undo this.
        commitPending();
        await committing;
        await saving;
        const result = await sendChange('/assistant/actions',
            { actions: actions.map(({ type, params, summary }) => ({ type, params, summary })) });
        if (result.error) {
            // Part or all of it may have run: offering Apply again could do it twice.
            buttons.remove();
            status.textContent = `Some changes may have been made: ${result.error}. Check your tasks before asking again.`;
            record('The user applied the changes, but it is not known which were made');
            await syncAllData();
            return;
        }
        buttons.remove();
        const outcomes = result.results.map(r => r.ok ? 'Done' : `Failed: ${r.error}`);
        card.querySelectorAll('li').forEach((item, i) => {
            item.className = result.results[i].ok ? 'done' : 'failed';
            item.append(` — ${outcomes[i]}`);
        });
        record(`The user applied the changes: ${actions.map((a, i) => `${a.summary}: ${outcomes[i]}`).join('; ')}`);
        await syncAllData();
    };
    document.getElementById('ai-chat-messages-container').appendChild(card);
}

// Only the newest proposal can be applied: an older one may repeat it.
function retireAIActions() {
    document.querySelectorAll('.ai-actions').forEach(card => card.retire?.());
}

// One line, with the rest folded away.
function appendAIError(summary, details) {
    const container = document.getElementById('ai-chat-messages-container');
    const div = document.createElement('div');
    div.className = 'ai-msg ai-msg-error';
    div.innerHTML = `${renderAssistantMarkdown(summary)}
        <details><summary>Details</summary><div>${renderAssistantMarkdown(details)}</div></details>`;
    container.appendChild(div);
}

function appendAITypingLoader() {
    const container = document.getElementById('ai-chat-messages-container');
    const div = document.createElement('div');
    div.className = 'ai-msg ai-msg-system';
    
    div.innerHTML = `
        <div class="ai-typing-loader">
            <span></span><span></span><span></span>
        </div>
    `;
    container.appendChild(div);
    return div;
}
