# Measure C# performance changes

Use this reference only for profiling, allocations, throughput, or a suspected hot path. Keep correctness and behavioral tests from the parent skill in force.

1. Describe a representative workload before changing code: inputs, sizes, distributions, and expected behavior. Capture a baseline and a correctness oracle.
2. Profile the real workload first. Use available .NET diagnostics (for example, `dotnet-counters` for CPU/allocation/GC indicators and `dotnet-trace` or an appropriate profiler to locate hotspots). Record runtime, environment, workload, and observations; do not claim an unmeasured bottleneck.
3. Isolate a confirmed candidate in a Release benchmark (BenchmarkDotNet when present and justified). Compare baseline and change on the same representative inputs, including allocation data where relevant. Re-run behavioral tests and verify output equivalence or the intended behavior.
4. Keep the simplest implementation that meets measured needs. Avoid pooling, `Span<T>`, unsafe code, custom data structures, parallelism, or pervasive immutability unless measurements justify complexity.
5. Report workload, baseline, tool/runtime, measurements, correctness evidence, and tradeoffs. Store transient captures and notes in repo `tmp/`; record durable conclusions in the appropriate Confluence research location only when useful and approved.

Do not add benchmark packages or CI thresholds solely because performance might matter later. Engine integration allocations require profiling at that boundary; pure .NET benchmark numbers do not measure native engine work.