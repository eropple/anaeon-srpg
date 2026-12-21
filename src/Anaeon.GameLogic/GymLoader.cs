namespace Anaeon.GameLogic;

/// <summary>
/// Starts battles from caller-supplied scenarios by gym name. Names match exactly, so they are
/// case-sensitive. The loader copies its inputs when it is constructed, so later changes to the
/// caller's collections, terrain arrays and item lists do not affect later loads.
/// </summary>
public sealed class GymLoader
{
    private readonly BattleScenario[] _scenarios;
    private readonly TerrainDefinition[] _terrain;
    private readonly ItemDefinition[] _items;

    public GymLoader(IEnumerable<BattleScenario> scenarios, IEnumerable<TerrainDefinition> terrain, IEnumerable<ItemDefinition> items)
    {
        ArgumentNullException.ThrowIfNull(scenarios);

        ArgumentNullException.ThrowIfNull(terrain);

        ArgumentNullException.ThrowIfNull(items);

        List<BattleScenario> scenarioSnapshots = [];
        foreach (var scenario in scenarios)
        {
            if (scenario is null)
            {
                throw new ArgumentNullException(nameof(scenarios), $"Scenarios must not contain a null entry (index {scenarioSnapshots.Count}).");
            }

            scenarioSnapshots.Add(SnapshotScenario(scenario));
        }

        _scenarios = [.. scenarioSnapshots];
        _terrain = [.. terrain];
        _items = [.. items];
    }

    /// <summary>
    /// Starts a fresh battle from the one scenario with exactly this name. The scenario's content is
    /// checked when the battle is built.
    /// </summary>
    /// <exception cref="ArgumentException">The name is blank, no scenario has it, or more than one does.</exception>
    public Battle Load(string name)
    {
        ArgumentNullException.ThrowIfNull(name);

        if (string.IsNullOrWhiteSpace(name))
        {
            throw new ArgumentException("Gym name must not be blank.", nameof(name));
        }

        BattleScenario? match = null;
        foreach (var scenario in _scenarios)
        {
            if (!string.Equals(scenario.Name, name, StringComparison.Ordinal))
            {
                continue;
            }

            if (match is not null)
            {
                throw new ArgumentException($"Gym name '{name}' is ambiguous because more than one scenario uses it.", nameof(name));
            }

            match = scenario;
        }

        if (match is null)
        {
            var knownNames = _scenarios.Length == 0
                ? "none"
                : $"'{string.Join("', '", _scenarios.Select(scenario => scenario.Name))}'";
            throw new ArgumentException($"Unknown gym name '{name}'. Known gym names: {knownNames}.", nameof(name));
        }

        return new Battle(match, _terrain, _items);
    }

    private static BattleScenario SnapshotScenario(BattleScenario scenario)
    {
        if (scenario.Terrain is null)
        {
            throw new ArgumentNullException(nameof(scenario), $"Scenario '{scenario.Name}' has no terrain grid.");
        }

        if (scenario.Units is null)
        {
            throw new ArgumentNullException(nameof(scenario), $"Scenario '{scenario.Name}' has no unit placements.");
        }

        return scenario with
        {
            Terrain = (string[,])scenario.Terrain.Clone(),
            Units = [.. scenario.Units.Select(placement => SnapshotPlacement(scenario.Name, placement))],
        };
    }

    private static UnitPlacement SnapshotPlacement(string scenarioName, UnitPlacement placement)
    {
        if (placement is null)
        {
            throw new ArgumentNullException(nameof(placement), $"Scenario '{scenarioName}' has a null unit placement.");
        }

        if (placement.ItemIds is null)
        {
            throw new ArgumentNullException(nameof(placement), $"Scenario '{scenarioName}': unit '{placement.Id}' has no item list.");
        }

        return placement with { ItemIds = [.. placement.ItemIds] };
    }
}
