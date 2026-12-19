---
level: 1
tags: [architecture]
---

# Architecture

Atreus is a single-user, self-hosted task manager: a plain HTML/CSS/JS web app served by a FastAPI server, which keeps tasks in Markdown files. Product intent is in `PRODUCT.md`.

```mermaid
flowchart LR
    B[Browser / PWA / Android wrapper] -- "REST /api" --> S[FastAPI server]
    S -- "WebSocket /ws" --> B
    S --> M[(Markdown vault + SQLite)]
    S -- "/api/assistant/chat" --> O[Ollama]
```

## Areas
- [[Backend]]: server, API, storage, assistant
- [[Frontend]]: views, syncing, task input
- [[Deployment]]: Docker, homeserver, Android
- [[Workflow]]: how a change is built, documented and reviewed

## How to read this
Each folder has a note with the folder's name, which summarises it. Go one folder down for more detail. The `level` property on each note is its depth.
