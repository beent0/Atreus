---
level: 2
tags: [architecture, workflow]
sources:
  - .github/workflows/release.yml
  - AGENTS.md
---

# Workflow

Every feature or fix follows these steps. Asking for one authorizes its commits, branch push and PR.

1. **Branch** from up-to-date `main` as `<type>/<slug>` (`feat/`, `fix/`, `docs/`, `chore/`), one branch per feature.
2. **Shape** the work with the mattpocock main flow. The user types `/grill-with-docs`, then `/to-spec` and `/to-tickets` when the work spans sessions; suggest the next one when it is due. A small, clear change starts at step 3. A hard bug starts with `diagnosing-bugs`.
3. **Build** with `tdd`, one red-green slice at a time. Where each test goes: [[Testing]].
4. **Commit** each green slice as its own conventional commit (`feat: …`), referencing its issue (`#12`) when there is one.
5. **Update** the notes: [[Architecture Update]].
6. **Review** the code and the notes: [[Feature Review]].
7. **Push** the branch and open a PR, writing the body with `pr`.

The user merges. Merging to `main` publishes nothing.

8. **Release** a big feature (a new feature or a visible redesign) once it is merged: from an up-to-date `main`, tag the next `vMAJOR.MINOR.PATCH` and push the tag. Asking for the feature's release is permission to tag; do not ask again. The tag publishes the APK and the Docker image ([[Android]], [[Docker]]). Each user updates their own machine; nothing is deployed for them. To try a branch on a phone first, tag it `vX.Y.0-testing.N` when the user asks ([[Docker#Release]]).

```sh
git switch main && git pull
git tag v1.2.0 && git push origin v1.2.0
```

Up: [[Architecture]]
