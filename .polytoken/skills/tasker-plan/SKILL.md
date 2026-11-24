---
description: Use for substantial Anaeon work that needs a bounded, reviewable implementation plan before changes begin. Separates plan approval from implementation and merge approval.
---

# Prepare an approved plan

1. Read `justfile` first for standard operations. Inspect the actual repository, applicable `AGENTS.md` files, and relevant durable docs; distinguish observed facts from assumptions.
2. Define outcome, scope, non-goals, open product questions, affected paths/interfaces, risks, documentation impact, and testable done-when criteria. Use `Anaeon` as the base namespace and `Anaeon.GameLogic` for engine-independent rules/simulation.
3. Write the working plan to `tmp/<task-slug>/plan.md`. Include ordered steps, acceptance criteria, verification commands/checks, and any separate review or integration decision needed. Keep task drafts, boards, and work logs in repo `tmp/`; promote only approved durable evidence/design/decisions to `docs/`.
4. Ask for independent review proportional to risk. Resolve substantive findings explicitly (fix, reasoned rebuttal, or defer); report non-convergence rather than extending review indefinitely.
5. Present the revised plan and ask for explicit approval before execution. Silence, an earlier request, or review feedback is not approval. Plan approval does not approve scope changes, finished-work acceptance, or merging.

For a small, clear task, skip the full planning process and ask a quick clarification in the session if needed. Use Lavish for decisions needing substantial background, comparisons, or visuals. Do not impose Jira, a fixed reviewer panel, or imagined repository structure.