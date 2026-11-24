# 0002: Run xUnit v3 tests through VSTest

- **Status:** Accepted
- **Date:** 2026-11-24

Use the VSTest runner with xUnit v3 for the headless solution. The test project references `xunit.v3.mtp-off` so that xUnit's default Microsoft Testing Platform dependencies do not conflict with the VSTest invocation under the .NET 10 SDK. The adapter is `xunit.runner.visualstudio`.

`just test` and `just check` use `tests/vstest.runsettings` to reject zero discovered tests. When upgrading packages or changing runners, verify that a passing test is discovered, a failing test fails the recipe, and an empty test assembly fails discovery. Do not substitute the default `xunit.v3` package without revisiting the runner and the zero-test check.

Sources: [xUnit v3 runner/package variants](https://xunit.net/docs/getting-started/v3/microsoft-testing-platform), [Microsoft's VSTest options](https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-test-vstest).
