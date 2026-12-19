## Model selection

When delegating to a subagent, set its model by the kind of work:

- **Planning**: Opus
- **Code**: Sonnet
- **Explore** (searching and reading the codebase): Haiku

## Feature workflow

Every feature or fix follows these steps. Asking for one authorizes its commits, branch push and PR.

1. **Branch** from up-to-date `main` as `<type>/<slug>` (`feat/`, `fix/`, `docs/`, `chore/`), one branch per feature.
2. **Shape** the work with the mattpocock main flow. The user types `/grill-with-docs`, then `/to-spec` and `/to-tickets` when the work spans sessions; suggest the next one when it is due. A small, clear change starts at step 3. A hard bug starts with `diagnosing-bugs`.
3. **Build** with `tdd`, one red-green slice at a time.
4. **Commit** each green slice as its own conventional commit (`feat: …`), referencing its issue (`#12`) when there is one.
5. **Review** with `mattpocock-skills:code-review` against `main`. Fix the findings, or tell the user why one stays, and commit the fixes.
6. **Push** the branch and open a PR, writing the body with `pr`.

The user merges. A push to `main` publishes the `latest` Docker image (`.github/workflows/docker-publish.yml`).
