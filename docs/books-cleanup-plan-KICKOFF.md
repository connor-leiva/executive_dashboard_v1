# Kickoff: Books Cleanup Plan v1 build (overnight, Dec 8 2026)

Repo: connor-leiva/executive_dashboard_v1, main at 5d8be9f (no drift from what the guide was written against).

1. First commit these docs to main via a small PR you merge yourself: `docs/Books Cleanup Plan v1.dc.html` (the visual target, uses existing `docs/support.js`), `docs/books-cleanup-plan-build-guide.md` (the spec), and this kickoff file. Do not modify them.
2. Follow the build guide exactly, in order, Phase 0 through Phase 9 (§10). The goal is a pixel-for-pixel match of the prototype's look in the real Plan tab, with every figure from the server (§9.3: copy look, not logic).
3. One branch and one PR per phase off the latest main. Run the gates for that phase (build:dashboard, pytest tests/test_books_cleanup_plan.py, node --test src/cleanup/plan/*.test.js, checks C1–C9), fill in that phase's §13 Build record, then merge the PR yourself (squash) and start the next phase. Connor pre-approved merging. Railway auto-deploys main.
4. Owner is asleep and has delegated all decisions. Build to the D1–D21 defaults; for §12 questions use the defaults the guide gives. For anything else ambiguous, decide using §3 principles, record the decision in §13 and in a DECISIONS section of the PR body, and keep going. Do NOT stop to ask questions.
5. Backend changes are additive only (§7). No migrations, no deletes, never drop or alter existing data, never run seed scripts against production, don't touch other tenants/workspaces, never print secrets.
6. Repo is public: sample "Club" numbers only, no real tenant figures or names in code, tests, docs or screenshots.
7. Phase 9: take the screenshots the guide asks for at 1680, 1440, 1280 and commit them where the guide says, and include the §9.5 check results in the final PR.
8. After each merge, post a one-line status in this chat: phase, PR URL, merged yes/no, tests passed.
