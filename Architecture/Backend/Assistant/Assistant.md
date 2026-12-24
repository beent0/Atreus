---
level: 3
tags: [architecture]
sources:
  - backend/routes/assistant.py
---

# Assistant

A chat endpoint backed by a local Ollama model (`/api/chat`, non-streaming, 40 s timeout).

```mermaid
sequenceDiagram
    Client->>Server: POST /api/assistant/chat (history)
    Server->>Ollama: system prompt + history
    Ollama-->>Server: reply with action tags
    Server->>Server: read the action tags, strip them
    Server-->>Client: clean reply + proposed actions
    Client->>Server: POST /api/assistant/actions (on Apply)
    Server-->>Client: one result per action
```

Nothing is changed by a reply. Each action comes back as `{type, params, summary}`, and the chat lists the summaries with Apply and Dismiss (`appendAIActions`). Apply first commits whatever waits for Undo or for the server, then posts them, shows Done or the reason beside each, and syncs. With no answer it says some may have been made and does not offer Apply again. A newer proposal takes the buttons off an older one. The history entry of the reply is rewritten to say what became of the proposal, so the model does not take it for done.

A failure also has status 200: `response` is one line and `error` holds the troubleshooting text and the raw error. The chat shows the line with the rest folded under Details, and leaves the unanswered question out of the history it sends ([[Frontend]]).

Detail: [[Prompt and Actions]]

Up: [[Backend]]
