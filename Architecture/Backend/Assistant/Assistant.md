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

Errors come back as an ordinary reply containing troubleshooting text, with status 200.

Detail: [[Prompt and Actions]]

Up: [[Backend]]
