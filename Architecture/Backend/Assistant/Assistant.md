---
level: 3
tags: [architecture]
sources:
  - backend/main.py
---

# Assistant

A chat endpoint backed by a local Ollama model (`/api/chat`, non-streaming, 40 s timeout).

```mermaid
sequenceDiagram
    Client->>Server: POST /api/assistant/chat (history)
    Server->>Ollama: system prompt + history
    Ollama-->>Server: reply with action tags
    Server->>Server: run actions, strip tags
    Server-->>Client: clean reply
```

A failure also has status 200: `response` is one line and `error` holds the troubleshooting text and the raw error. The chat shows the line with the rest folded under Details, and leaves the unanswered question out of the history it sends ([[Frontend]]).

Detail: [[Prompt and Actions]]

Up: [[Backend]]
