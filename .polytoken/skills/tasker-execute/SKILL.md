---
description: Use to implement a substantial Anaeon task after its concrete plan has been explicitly approved, and to report acceptance evidence without assuming merge permission.
---

# Execute an approved plan

1. Read the approved `tmp/<task-slug>/plan.md`, repository instructions, and `justfile`. Confirm the current work still matches the approved scope and workspace. Stop and ask if the handoff is missing, contradictory, or materially stale.
2. Implement only approved work. Use one writer by default; parallelize only independent units with clear interfaces and disjoint write sets. Ask before material scope or product-design changes.
3. Keep simulation and rules in `Anaeon.GameLogic`, independent of engine APIs. Follow the applicable `howto-code-in-csharp` guidance. Preserve user changes; do not reset, clean, or overwrite unrelated work.
4. Verify against each acceptance criterion. Use the named project recipes from `justfile`; run `just check` when appropriate. Report each check as passed, failed, skipped, or not applicable with evidence. A skipped check is not a pass.
5. Review correctness, behavioral test quality, and documentation coverage proportional to risk. Record temporary notes under repo `tmp/`; place only approved durable research, game design, and decisions in their corresponding `docs/` sections.
6. Report changes, evidence, skipped checks, and remaining risks; request human acceptance. Integration is a separate decision: use `merge-lock` and obtain explicit approval for a local squash merge. Never push.

A quick, low-risk change need not acquire a heavyweight plan or review process. Do not use Jira or create tickets.