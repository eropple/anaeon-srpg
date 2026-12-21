namespace Anaeon.GameLogic;

/// <summary>
/// One freshly started battle. Building it validates the scenario against the supplied terrain and
/// item definitions and copies everything the battle needs, so later changes to the scenario do not
/// affect the battle.
/// </summary>
public sealed class Battle
{
    public Battle(BattleScenario scenario, IEnumerable<TerrainDefinition> terrain, IEnumerable<ItemDefinition> items)
    {
        ArgumentNullException.ThrowIfNull(scenario);

        ArgumentNullException.ThrowIfNull(terrain);

        ArgumentNullException.ThrowIfNull(items);

        if (string.IsNullOrWhiteSpace(scenario.Name))
        {
            throw new ArgumentException("Scenario name must not be blank.", nameof(scenario));
        }

        var terrainById = BuildDefinitionLookup(terrain, definition => definition.Id, "terrain", nameof(terrain), scenario.Name);
        var itemById = BuildDefinitionLookup(items, definition => definition.Id, "item", nameof(items), scenario.Name);
        var mapTerrain = ResolveTerrain(scenario, terrainById);
        var units = ResolveUnits(scenario, itemById);

        Name = scenario.Name;
        Map = new BattleMap(mapTerrain, scenario.BoardBounds, units);
        Units = units.AsReadOnly();
    }

    /// <summary>The name of the scenario this battle was built from.</summary>
    public string Name { get; }

    public BattleMap Map { get; }

    /// <summary>Every unit on the board, in the order the scenario placed them.</summary>
    public IReadOnlyList<Unit> Units { get; }

    private static Dictionary<string, TDefinition> BuildDefinitionLookup<TDefinition>(
        IEnumerable<TDefinition> definitions,
        Func<TDefinition, string?> idOf,
        string definitionKind,
        string paramName,
        string scenarioName)
        where TDefinition : class
    {
        var lookup = new Dictionary<string, TDefinition>(StringComparer.Ordinal);
        foreach (var definition in definitions)
        {
            if (definition is null)
            {
                throw new ArgumentNullException(paramName, $"Scenario '{scenarioName}': the {definitionKind} definitions contain a null entry.");
            }

            var id = idOf(definition);
            if (string.IsNullOrWhiteSpace(id))
            {
                throw new ArgumentException($"Scenario '{scenarioName}': a {definitionKind} definition has a blank id.", paramName);
            }

            if (!lookup.TryAdd(id, definition))
            {
                throw new ArgumentException($"Scenario '{scenarioName}': {definitionKind} definition id '{id}' is defined more than once.", paramName);
            }
        }

        return lookup;
    }

    private static TerrainDefinition[,] ResolveTerrain(BattleScenario scenario, Dictionary<string, TerrainDefinition> terrainById)
    {
        var source = scenario.Terrain ?? throw new ArgumentNullException(nameof(scenario), $"Scenario '{scenario.Name}' has no terrain grid.");
        var rows = source.GetLength(0);
        var columns = source.GetLength(1);
        if (rows == 0 || columns == 0)
        {
            throw new ArgumentException($"Scenario '{scenario.Name}' has an empty terrain grid of {rows} rows by {columns} columns.", nameof(scenario));
        }

        ValidateBoardBounds(scenario, new Bounds(0, 0, columns, rows));

        var resolved = new TerrainDefinition[rows, columns];
        for (var y = 0; y < rows; y++)
        {
            for (var x = 0; x < columns; x++)
            {
                var position = new Position(x, y);
                resolved[y, x] = ResolveTerrainAt(scenario, source[y, x], position, terrainById);
            }
        }

        return resolved;
    }

    private static void ValidateBoardBounds(BattleScenario scenario, Bounds mapBounds)
    {
        var board = scenario.BoardBounds;
        if (board.Width <= 0 || board.Height <= 0)
        {
            throw new ArgumentException($"Scenario '{scenario.Name}' board bounds {board} must have a positive width and height.", nameof(scenario));
        }

        if (board.X < 0 || board.Y < 0 || board.X + board.Width > mapBounds.Width || board.Y + board.Height > mapBounds.Height)
        {
            throw new ArgumentException($"Scenario '{scenario.Name}' board bounds {board} must lie within the map bounds {mapBounds}.", nameof(scenario));
        }
    }

    private static TerrainDefinition ResolveTerrainAt(BattleScenario scenario, string? terrainId, Position position, Dictionary<string, TerrainDefinition> terrainById)
    {
        if (string.IsNullOrWhiteSpace(terrainId))
        {
            throw new ArgumentException($"Scenario '{scenario.Name}': terrain at {position} is blank.", nameof(scenario));
        }

        if (!terrainById.TryGetValue(terrainId, out var definition))
        {
            throw new ArgumentException($"Scenario '{scenario.Name}': terrain at {position} references unknown terrain id '{terrainId}'.", nameof(scenario));
        }

        return definition;
    }

    private static List<Unit> ResolveUnits(BattleScenario scenario, Dictionary<string, ItemDefinition> itemById)
    {
        var placements = scenario.Units ?? throw new ArgumentNullException(nameof(scenario), $"Scenario '{scenario.Name}' has no unit placements.");
        var board = scenario.BoardBounds;
        var firstPositionById = new Dictionary<string, Position>(StringComparer.Ordinal);
        var occupantIdByPosition = new Dictionary<Position, string>();
        List<Unit> units = [];
        for (var index = 0; index < placements.Count; index++)
        {
            var placement = placements[index] ?? throw new ArgumentNullException(nameof(scenario), $"Scenario '{scenario.Name}': unit placement {index} is null.");
            var position = placement.Position;
            if (string.IsNullOrWhiteSpace(placement.Id))
            {
                throw new ArgumentException($"Scenario '{scenario.Name}': the unit placement at {position} has a blank id.", nameof(scenario));
            }

            var id = placement.Id;
            if (!board.Contains(position))
            {
                throw new ArgumentException($"Scenario '{scenario.Name}': unit '{id}' is placed at {position}, which is outside the board bounds {board}.", nameof(scenario));
            }

            if (firstPositionById.TryGetValue(id, out var firstPosition))
            {
                throw new ArgumentException($"Scenario '{scenario.Name}': unit id '{id}' is used by the placements at {firstPosition} and {position}.", nameof(scenario));
            }

            if (occupantIdByPosition.TryGetValue(position, out var occupantId))
            {
                throw new ArgumentException($"Scenario '{scenario.Name}': unit '{id}' is placed at {position}, where unit '{occupantId}' is already placed.", nameof(scenario));
            }

            if (string.IsNullOrWhiteSpace(placement.CharacterName))
            {
                throw new ArgumentException($"Scenario '{scenario.Name}': unit '{id}' has a blank character name.", nameof(scenario));
            }

            var inventory = ResolveInventory(scenario, id, placement.ItemIds, itemById);
            firstPositionById.Add(id, position);
            occupantIdByPosition.Add(position, id);
            units.Add(new Unit(id, new Character(placement.CharacterName, inventory), position));
        }

        return units;
    }

    private static List<ItemDefinition> ResolveInventory(BattleScenario scenario, string unitId, IReadOnlyList<string>? itemIds, Dictionary<string, ItemDefinition> itemById)
    {
        if (itemIds is null)
        {
            throw new ArgumentNullException(nameof(itemIds), $"Scenario '{scenario.Name}': unit '{unitId}' has no item list.");
        }

        List<ItemDefinition> inventory = [];
        foreach (var itemId in itemIds)
        {
            if (string.IsNullOrWhiteSpace(itemId))
            {
                throw new ArgumentException($"Scenario '{scenario.Name}': unit '{unitId}' has a blank item id.", nameof(scenario));
            }

            if (!itemById.TryGetValue(itemId, out var item))
            {
                throw new ArgumentException($"Scenario '{scenario.Name}': unit '{unitId}' references unknown item id '{itemId}'.", nameof(scenario));
            }

            inventory.Add(item);
        }

        return inventory;
    }
}
