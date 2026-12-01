# Kickoff: Axcion portal and LMS revamp

What is in this folder:

- `PORTAL-LMS-REVAMP-SPEC.md` — build spec v1.2. The contract.
- `prototype/` — the 28 prototype artboards as source (`.dc.html`) plus `canvas.json`. Reference for pixels, copy and behaviour. The live, clickable version is at https://claude.ai/artifact/RXXBojPscSdBwJZdhayGGD
- This file — the prompt to start Claude Code on phase 1.

Opening the prototype files outside Claude: they expect a `support.js` beside them, the way the other `.dc.html` files in `docs/` do. That has not been tested with these files, and the five logo images will not load outside the canvas. For looking at the design, use the link.

---

## Prompt for Claude Code (phase 1)

Paste this at the root of `executive_dashboard_v1`.

> Read `PORTAL-LMS-REVAMP-SPEC.md` (v1.2) in full before changing anything. It is the contract. The files in `prototype/` are the reference for pixels, copy and behaviour, not code to copy.
>
> Build phase 1 only: the seven bug fixes in section 8. No schema changes.
>
> Rules for this work:
> - One PR for this phase, branched from main.
> - Before fix 4, run lookup B from section 13 and show me the result. Do not change the converter until we know the cause.
> - Keep the backend suite green and `frontend/scripts/check-no-mock-data.sh` clean. Put the real command output for both in the PR description, with before and after screenshots of fixes 1, 2, 3 and 5.
> - Production is the only environment and it holds real content. Follow section 10.1: never delete existing rows, use scratch rows only.
> - If the code disagrees with the spec, stop and ask. Do not resolve it by picking.

## After phase 1

Ask for one phase at a time, in the order of section 10. Two things only you can do along the way:

1. **Before phase 2:** run lookup A (section 13) so you know what Utah Life's portal wears today.
2. **In phase 4:** review the re-typing dry-run CSV before anyone runs `--apply`, and make sure the database is backed up before migration `0111`.
