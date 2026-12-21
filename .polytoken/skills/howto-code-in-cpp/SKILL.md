---
description: Use when implementing, changing, testing, or reviewing Anaeon C++ code. Covers ownership, strong types, checked arithmetic, deterministic simulation and replay tests.
---
# Write and review C++ for Anaeon

Use C++20 with conventional headers and source files, not modules. Keep the simulation independent of Unreal, the TUI and platform APIs. Inject dependencies explicitly. Presentation consumes simulation results; it does not calculate game rules. Apply the simulation restrictions below to the core, not to rendering.

## Compiler portability

Use Clang for development and verification for now. Keep builds warning-free in strict C++20 mode with compiler extensions disabled. Prefer standard C++ over compiler-specific facilities. If an extension is necessary, isolate it and provide an equivalent MSVC implementation or portable fallback in the same change. A TODO or a branch that silently drops a check is not a fallback. Keep compiler-specific flags scoped to the appropriate toolchain. Do not claim MSVC compatibility based on a Clang build.

## Minimize coordinated edits

Before adding a rule, identify who owns it and what else must change. Repeated syntax is fine; don't maintain the same knowledge in several places. Keep game logic straightforward enough to extend by example. Reserve sophisticated templates or generation for infrastructure that eliminates coordinated edits or enforces invariants. Get additional review for such infrastructure.

For example, adding an Effect should not require synchronizing independent lists in a factory, serializer and dispatcher. Prefer a single definition and exhaustive handling. For a closed `std::variant`, avoid a catch-all visitor that silently accepts new alternatives. Ask what fails if a handler is forgotten: prefer a compile failure, or load-time validation for external content.

## Types and failures

- Treat bare integers in domain APIs as suspect. Give identifiers and confusable quantities distinct types, not aliases. Require explicit conversion to and from storage types. Allow meaningful operations only: subtract a `MovementCost` from a `MovementAllowance`, but never add two `UnitId`s.
- In the core, use neither exceptions nor RTTI (`dynamic_cast`, `typeid`). Use `std::optional<T>` for normal absence, such as an empty square. Return a `[[nodiscard]] Result<T, E>` for recoverable failures, such as an illegal Order. Treat ignored-result warnings as build errors.
- Validate content and commands at the boundary. Identify the offending input in errors. Reserve always-on invariant checks for impossible internal states; never rely on debug-only assertions for correctness.

## Ownership and lifetime

- Prefer values. Borrow by `const T&` to read or `T&` to change. Raw pointers are nullable, non-owning borrows only. Use RAII, not manual `new` or `delete`. Prefer `std::unique_ptr` when dynamic ownership is necessary. Require architectural justification for `std::shared_ptr`.
- Make battle state independently copyable. Store persistent entity relationships as typed IDs, never addresses. Keep immutable content outside the snapshot. A restored battle must not refer into the original battle.
- Default to `std::vector` for sequences, `std::array` for fixed sizes, `std::span` for borrowed contiguous ranges and `std::map` for keyed data. Require profiling evidence to switch to a hash map for speed.
- Check for accidental copies in mutation loops. Check every stored view, iterator and reference against the owner's lifetime and possible invalidation by callbacks or mutations. For example, retain a Unit ID across a reinforcement spawn and look it up again afterward: vector growth may invalidate the original borrow.

## Deterministic simulation

- No floating point. Centralize fixed-point arithmetic at scale 1,000 with signed 32-bit storage. Widen to signed 64-bit before multiplication or scaling for division. Round to nearest for fixed-point results; require explicit rounding when converting to whole units. Specify the halfway rule before implementing it.
- Check overflow and division by zero in every build, before undefined behavior or narrowing. Never silently wrap or clamp domain arithmetic. Isolate and document any intentional unsigned wraparound inside the PRNG.
- Define gameplay order and tie-breakers explicitly. Never let incidental traversal order, addresses or hash iteration decide trigger priority or which Unit consumes a draw.
- The engine owns the PRNG, seeding and unbiased mapping from raw draws to rolls. Do not use standard-library random distributions. Battle rules and AI share one pre-seeded stream. Save its full state in checkpoints. Forecasts must not peek or draw. Presentation and Lua have no direct access; scripts declare probabilistic Effects for the engine to resolve.

## Required tests and review

When implementing or changing simulation behavior, add or extend deterministic regression tests with the affected feature. Reuse fixtures across supported targets.

1. Fix content, initial state, seed and Orders. Assert the expected **ordered Effects and final battle state**, including PRNG state, on each supported platform. Compare domain values, not raw object bytes. Two identical runs alone cannot detect a stable regression.
2. Restore a checkpoint at a Unit action boundary, insert extra forecasts, replay the same Orders and compare the resulting history and state with uninterrupted execution. Cover skipped combat steps consuming no draws.
3. For randomness changes, test known seed-to-output vectors, bounded rolls and draw consumption including AI. For arithmetic changes, cover limits, negative values, ties, overflow and zero divisors. Investigate changed expectations before updating fixtures.

Read `justfile` first. Run `just check` and applicable native checks. Verify warnings as errors, formatting, static analysis and sanitizer coverage where configured. Report missing checks and untested targets explicitly; a passing non-native suite does not verify C++.
