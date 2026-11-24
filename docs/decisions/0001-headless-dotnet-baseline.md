# 0001: Use .NET 10 LTS for the headless core

- **Status:** Accepted
- **Date:** 2026-11-24

## Decision

Use .NET 10 LTS to build and test the engine-independent C# rules and content core, targeting `net10.0`. Pin the same SDK version in mise and `global.json`; use the same version in CI when it is added. Godot integration is outside this setup step.

## Rationale

[.NET 8 is out of support](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core). .NET 10 is a supported LTS release and aligns with [Godot 4.8's move to .NET 10](https://github.com/godotengine/godot/pull/123738). .NET 11 is also supported, but public evidence did not establish a .NET 11 Godot export path for either Nintendo Switch generation. The build SDK, the core library's target framework, and the runtime in a platform export are separate choices.

## Consequences

This decision does not establish Switch compatibility. Keep Godot and platform APIs out of the core. When selecting a console port, confirm the supported Godot template, target framework, and runtime with the provider, then verify a representative export on a licensed devkit. If the export project needs an older target, retarget or multitarget the core and check its API and dependency compatibility. [Godot's console documentation](https://godotengine.org/consoles/) explains why console templates are distributed separately.
