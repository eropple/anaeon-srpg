---
description: Use when implementing, changing, or reviewing Anaeon C# code, especially engine-independent rules, simulation, validation, and behavioral tests. For measured profiling or optimization, also read the linked performance reference.
---

# Write and review C# for Anaeon

Keep the domain understandable and correct before optimizing. The base namespace is `Anaeon`; simulation and rules belong in `Anaeon.GameLogic`. Do not add Godot or platform APIs to the core.

1. Find the owning state and its invariants. Make state transitions and action preconditions explicit; choose encapsulated mutable state or immutable snapshots based on actual needs. Beware that records and `with` are shallow copies when members reference mutable collections.
2. Keep external input at a boundary: parse into transport data, validate required values, ranges, duplicate identifiers and references, then construct domain state. Return errors with useful source/field context; nullable annotations alone do not validate input.
3. Make randomness and other variable inputs controllable (inject a `Random` or equivalent source, and a clock when relevant). Test behavior with fixed seeds when appropriate; do not assume `Random` sequences remain identical across runtime versions.
4. Test observable behavior and invariants: successful transitions, rejected actions leaving state unchanged, boundary cases, sequences of actions, and preview/execution agreement. Tests should not depend on an engine. For algorithms, compare against a simple independent oracle on small inputs.
5. Use the repository's established abstractions and pinned tools rather than inventing APIs or dependencies. Read `justfile` before choosing a standard command and finish with `just check` when appropriate.

For profiling, allocations, hot paths, or throughput work, also read [`references/performance.md`](references/performance.md). Keep correctness tests active while changing performance. Do not introduce mechanics, replay guarantees, content formats, or engine integrations without an approved requirement.