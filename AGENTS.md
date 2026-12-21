# Anaeon

Anaeon is a strategy RPG. The SDK, TUI executable, and test hosts use .NET 10; the engine-independent `Anaeon.GameLogic` library targets .NET 8 as a compatibility choice. `Anaeon` is the base namespace, and the core owns simulation, rules, and their content model. Keep Godot and platform APIs out of the core. An actual Godot export remains unverified. Tests live under `tests/`.

For interactive development, `just run-tui` launches a disposable development client. Use Q, Escape, or Ctrl+C to exit. It is a development aid, not a production client.

## Conversation

The user often reads on a phone. Aim for two short paragraphs per reply unless asked for more detail. In design discussions, work through one decision at a time rather than explaining the entire problem in one pass.

## Dependency injection

Inject dependencies explicitly through constructors or method parameters throughout the repository. Even game-wide dependencies such as item and terrain palettes must be supplied by the caller so tests can substitute their own instances. Do not use static state, globally accessible singletons, or service locators for convenience. If a technical constraint requires static access, document why and isolate it at the boundary that requires it.

## Repository operations

- **Look in `justfile` first** for any standard operation. Run `just` to list recipes. When a recipe is missing, check for an existing script or other implementation before creating anything. Expose existing functionality if found; otherwise add the new functionality and its recipe together. Recipes may delegate to scripts. Use the same recipes in CI and agent sessions.
- Bootstrap with Git and mise installed. Review and trust this repository's tool configuration with `mise trust`, then run `mise exec just -- just setup`. If `just` is not active in your shell, use `mise exec just -- just <recipe>` for later commands too. Merge-lock recipes also require Git 2.38 or newer and Python 3.10 or newer with `fcntl` on Linux or macOS.
- Use `just check` before handing off changes. It verifies locked dependencies and formatting, builds Release with warnings as errors, and runs the built tests. `just fmt` and `just update-locks` are explicit changes, not part of verification.

## Instructions and artifacts

- This repository is agent-facing. Use `AGENTS.md` for shared instructions, not `README.md`. Put needed machine-specific instructions in untracked `AGENTS.local.md` files.
- For discussions leading to vision documents or PRDs, read [Discussing Vision Documents and PRDs](https://polytoken.atlassian.net/wiki/spaces/ANAEON/pages/63963137) and the [Anaeon LLM anchoring](https://polytoken.atlassian.net/wiki/spaces/ANAEON/pages/62915118), resolving its included shared anchoring. This workflow does not apply to technical solutioning. If Confluence is unavailable, report it rather than inventing its instructions.
- Project research and technical decisions live in [Anaeon on Confluence](https://polytoken.atlassian.net/wiki/spaces/ANAEON). Check applicable anchoring and distinguish evidence, exploratory material, and adopted decisions.
- Put agent-created logs, drafts, plans, review boards, and temporary files under this checkout's ignored `tmp/`, never system `/tmp`. Point tools at repo-local scratch when they support it. Tool installations and harness-managed session state are separate from project scratch.

## Planning, review, and integration

- Ask quick questions and clarifications in the session window. Use Lavish for decisions that need substantial background, comparisons, or visuals. Review feedback is not approval to expand scope or land changes.
- Use `vision` for game intent, `tasker-plan` and `tasker-execute` for substantial work, and `howto-code-in-csharp` for C# implementation or review. Use `merge-lock` before integrating into `main` or recovering an interrupted integration. Obtain separate operator approval to integrate; the machine-local lock does not grant it.
