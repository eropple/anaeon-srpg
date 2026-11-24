# Anaeon

Anaeon is a strategy RPG. The current repository is a headless .NET 10 C# foundation: `Anaeon` is the base namespace, and `Anaeon.GameLogic` owns simulation, rules, and their content model. Keep Godot and platform APIs out of the core. Tests live under `Anaeon.GameLogic.Tests`.

## Repository operations

- **Look in `justfile` first** for any standard operation. Run `just` to list recipes. When a recipe is missing, check for an existing script or other implementation before creating anything. Expose existing functionality if found; otherwise add the new functionality and its recipe together. Recipes may delegate to scripts. Use the same recipes in CI and agent sessions.
- Bootstrap with Git and mise installed. Review and trust this repository's tool configuration with `mise trust`, then run `mise exec just -- just setup`. If `just` is not active in your shell, use `mise exec just -- just <recipe>` for later commands too. Merge-lock recipes also require Git 2.38 or newer and Python 3.10 or newer with `fcntl` on Linux or macOS.
- Use `just check` before handing off changes. It verifies locked dependencies and formatting, builds Release with warnings as errors, and runs the built tests. `just fmt` and `just update-locks` are explicit changes, not part of verification.

## Instructions and artifacts

- This repository is agent-facing. Use `AGENTS.md` for shared instructions, not `README.md`. Put needed machine-specific instructions in untracked `AGENTS.local.md` files.
- `docs/research/` holds durable evidence; `docs/game-design/` holds approved game design; `docs/decisions/` records enduring decisions and tradeoffs. See [docs/AGENTS.md](docs/AGENTS.md).
- Put agent-created logs, drafts, plans, review boards, and temporary files under this checkout's ignored `tmp/`, never system `/tmp`. Point tools at repo-local scratch when they support it. Tool installations and harness-managed session state are separate from project scratch.

## Planning, review, and integration

- Ask quick questions and clarifications in the session window. Use Lavish for decisions that need substantial background, comparisons, or visuals. Review feedback is not approval to expand scope or land changes.
- Use `vision` for game intent, `tasker-plan` and `tasker-execute` for substantial work, and `howto-code-in-csharp` for C# implementation or review. Use `merge-lock` before integrating into `main` or recovering an interrupted integration. Obtain separate operator approval to integrate; the machine-local lock does not grant it.
