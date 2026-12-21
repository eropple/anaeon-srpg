using Xunit;

namespace Anaeon.GameLogic.Tests;

/// <summary>Loading named gyms from in-memory scenarios, and the invalid scenarios and names the loader must reject.</summary>
public sealed class GymLoaderTests
{
    private readonly TerrainDefinition[] _terrain = [new("grass"), new("wall"), new("water"), new("ford"), new("planks"), new("cliff")];

    private readonly ItemDefinition[] _items = [new("sword"), new("potion"), new("lance"), new("axe")];

    /// <summary>The ways a scenario can be invalid. Each one must be rejected by naming the failing input.</summary>
    public enum ScenarioDefect
    {
        DuplicateUnitId,
        DuplicateSquare,
        UnitOnScenery,
        UnitEastOfMap,
        UnitWestOfMap,
        BoardBeyondMap,
        BoardHasNoArea,
        BoardStartsBeforeMap,
        MissingTerrain,
        MissingItem,
    }

    [Fact]
    public void LoadsExactGym()
    {
        var loader = CreateLoader(Crossing(), Bridge());

        var crossing = loader.Load("Crossing").Map;
        var bridge = loader.Load("Bridge").Map;

        Assert.Equal("ford", crossing.TerrainAt(new Position(2, 1)).Id);
        Assert.Equal("water", crossing.TerrainAt(new Position(4, 3)).Id);
        var scout = Assert.IsType<Unit>(crossing.UnitAt(new Position(1, 1)));
        Assert.Equal("scout", scout.Id);
        Assert.Equal("Pip", scout.Character.Name);
        AssertCarries(scout, ["sword", "potion"]);
        var knight = Assert.IsType<Unit>(crossing.UnitAt(new Position(3, 2)));
        Assert.Equal("knight", knight.Id);
        Assert.Equal("Roland", knight.Character.Name);
        AssertCarries(knight, ["lance"]);

        Assert.Equal("planks", bridge.TerrainAt(new Position(1, 0)).Id);
        Assert.Equal("cliff", bridge.TerrainAt(new Position(0, 0)).Id);
        var raider = Assert.IsType<Unit>(bridge.UnitAt(new Position(1, 0)));
        Assert.Equal("raider", raider.Id);
        Assert.Equal("Vex", raider.Character.Name);
        AssertCarries(raider, ["axe"]);
        var mage = Assert.IsType<Unit>(bridge.UnitAt(new Position(2, 2)));
        Assert.Equal("mage", mage.Id);
        Assert.Equal("Ise", mage.Character.Name);
        AssertCarries(mage, []);

        // Neither battle holds anything that was placed in the other gym.
        Assert.Null(crossing.UnitAt(new Position(1, 0)));
        Assert.Null(bridge.UnitAt(new Position(1, 1)));
        Assert.Null(crossing.PositionOf("raider"));
        Assert.Null(bridge.PositionOf("scout"));
    }

    [Fact]
    public void IsolatesLoads()
    {
        // The loader is given these same list and array instances, which this test keeps.
        List<string> scoutItemIds = ["sword", "potion"];
        var scout = new UnitPlacement("scout", "Pip", new Position(1, 1), scoutItemIds);
        List<UnitPlacement> placements = [scout];
        string[,] terrain = CrossingTerrain();
        var loader = CreateLoader(new BattleScenario("Crossing", terrain, new Bounds(1, 1, 3, 2), placements));
        var first = loader.Load("Crossing").Map;

        scoutItemIds.Clear();
        scoutItemIds.Add("axe");
        terrain[1, 1] = "lava";
        placements.Clear();

        var firstScout = Assert.IsType<Unit>(first.UnitAt(new Position(1, 1)));
        AssertCarries(firstScout, ["sword", "potion"]);
        Assert.Equal("ford", first.TerrainAt(new Position(1, 1)).Id);

        var second = loader.Load("Crossing").Map;
        var secondScout = Assert.IsType<Unit>(second.UnitAt(new Position(1, 1)));
        AssertCarries(secondScout, ["sword", "potion"]);
        Assert.Equal("ford", second.TerrainAt(new Position(1, 1)).Id);
        Assert.NotSame(firstScout, secondScout);
        Assert.NotSame(firstScout.Character.Inventory, secondScout.Character.Inventory);
    }

    [Fact]
    public void MapsPlacements()
    {
        var map = CreateLoader(Corners()).Load("Corners").Map;

        Assert.Equal(new Bounds(0, 0, 5, 4), map.MapBounds);
        Assert.Equal(new Bounds(1, 1, 3, 2), map.BoardBounds);

        // Units stand on all four corners of the offset board.
        AssertUnitAt(map, "scout", "Pip", 1, 1);
        AssertUnitAt(map, "knight", "Roland", 3, 1);
        AssertUnitAt(map, "archer", "Mara", 1, 2);
        AssertUnitAt(map, "mage", "Ise", 3, 2);

        Assert.Null(map.UnitAt(new Position(2, 1)));
        Assert.Null(map.UnitAt(new Position(2, 2)));
        Assert.Null(map.PositionOf("nobody"));

        // Scenery around the board can be read but holds no unit.
        Assert.Equal("wall", map.TerrainAt(new Position(0, 0)).Id);
        Assert.Equal("wall", map.TerrainAt(new Position(4, 2)).Id);
        Assert.Null(map.UnitAt(new Position(0, 0)));

        // Placing a unit on that scenery is rejected by naming the unit.
        var ghostOnScenery = Corners(Placement("ghost", "Wisp", 0, 1));
        var exception = Assert.ThrowsAny<ArgumentException>(() => CreateLoader(ghostOnScenery).Load("Corners"));
        Assert.Contains("ghost", exception.Message);
    }

    [Theory]
    [InlineData(ScenarioDefect.DuplicateUnitId, "scout")]
    // knight is the unit whose placement collides with the unit already on its square.
    [InlineData(ScenarioDefect.DuplicateSquare, "knight")]
    [InlineData(ScenarioDefect.UnitOnScenery, "scout")]
    [InlineData(ScenarioDefect.UnitEastOfMap, "scout")]
    [InlineData(ScenarioDefect.UnitWestOfMap, "scout")]
    [InlineData(ScenarioDefect.BoardBeyondMap, "Broken")]
    [InlineData(ScenarioDefect.BoardHasNoArea, "Broken")]
    [InlineData(ScenarioDefect.BoardStartsBeforeMap, "Broken")]
    [InlineData(ScenarioDefect.MissingTerrain, "lava")]
    [InlineData(ScenarioDefect.MissingItem, "phoenix-down")]
    public void RejectsInvalidScenario(ScenarioDefect defect, string expectedInMessage)
    {
        var exception = Assert.ThrowsAny<ArgumentException>(() => CreateLoader(BrokenScenario(defect)).Load("Broken"));

        Assert.Contains(expectedInMessage, exception.Message);
    }

    [Theory]
    [InlineData("Crossing", "Bridge", "")]
    [InlineData("Crossing", "Bridge", " ")]
    [InlineData("Crossing", "Bridge", "crossing")]
    [InlineData("Crossing", "Bridge", "Ravine")]
    [InlineData("Crossing", "Crossing", "Crossing")]
    public void RejectsInvalidGymName(string firstGymName, string secondGymName, string requestedName)
    {
        var exception = Assert.ThrowsAny<ArgumentException>(() => CreateLoader(NamedScenario(firstGymName), NamedScenario(secondGymName)).Load(requestedName));

        // A blank request has no name for the message to repeat.
        if (!string.IsNullOrWhiteSpace(requestedName))
        {
            Assert.Contains(requestedName, exception.Message);
        }
    }

    private GymLoader CreateLoader(params BattleScenario[] scenarios) => new(scenarios, _terrain, _items);

    private static BattleScenario Crossing() => new("Crossing", CrossingTerrain(), new Bounds(1, 1, 3, 2), [Placement("scout", "Pip", 1, 1, "sword", "potion"), Placement("knight", "Roland", 3, 2, "lance")]);

    private static BattleScenario Bridge() => new("Bridge", BridgeTerrain(), new Bounds(1, 0, 2, 3), [Placement("raider", "Vex", 1, 0, "axe"), Placement("mage", "Ise", 2, 2)]);

    private static UnitPlacement[] CornerUnits() => [Placement("scout", "Pip", 1, 1), Placement("knight", "Roland", 3, 1), Placement("archer", "Mara", 1, 2), Placement("mage", "Ise", 3, 2)];

    private static BattleScenario Corners(params UnitPlacement[] extraUnits) => new("Corners", CornersTerrain(), new Bounds(1, 1, 3, 2), [.. CornerUnits(), .. extraUnits]);

    private static BattleScenario NamedScenario(string name) => new(name, TerrainGrid(["grass", "grass"], ["grass", "grass"]), new Bounds(0, 0, 2, 2), [Placement("scout", "Pip", 0, 0)]);

    private static BattleScenario Broken() => new("Broken", BrokenTerrain(), new Bounds(1, 0, 2, 3), [Placement("scout", "Pip", 1, 0, "sword"), Placement("knight", "Roland", 2, 2, "lance")]);

    private static BattleScenario BrokenScenario(ScenarioDefect defect)
    {
        return defect switch
        {
            ScenarioDefect.DuplicateUnitId => Broken() with { Units = [Placement("scout", "Pip", 1, 0), Placement("scout", "Bo", 2, 2)] },
            ScenarioDefect.DuplicateSquare => Broken() with { Units = [Placement("scout", "Pip", 1, 1), Placement("knight", "Roland", 1, 1)] },
            ScenarioDefect.UnitOnScenery => Broken() with { Units = [Placement("scout", "Pip", 0, 0)] },
            ScenarioDefect.UnitEastOfMap => Broken() with { Units = [Placement("scout", "Pip", 4, 1)] },
            ScenarioDefect.UnitWestOfMap => Broken() with { Units = [Placement("scout", "Pip", -1, 1)] },
            ScenarioDefect.BoardBeyondMap => Broken() with { BoardBounds = new Bounds(1, 0, 4, 3) },
            ScenarioDefect.BoardHasNoArea => Broken() with { BoardBounds = new Bounds(1, 0, 0, 3) },
            ScenarioDefect.BoardStartsBeforeMap => Broken() with { BoardBounds = new Bounds(-1, 0, 2, 3) },
            ScenarioDefect.MissingTerrain => Broken() with { Terrain = TerrainGrid(["wall", "grass", "grass", "wall"], ["wall", "lava", "grass", "wall"], ["wall", "grass", "grass", "wall"]) },
            ScenarioDefect.MissingItem => Broken() with { Units = [Placement("scout", "Pip", 1, 0, "sword", "phoenix-down")] },
            _ => throw new ArgumentOutOfRangeException(nameof(defect), defect, "No broken scenario is defined for this defect."),
        };
    }

    private static string[,] CrossingTerrain() =>
        TerrainGrid(
            ["wall", "wall", "wall", "wall", "wall"],
            ["wall", "ford", "ford", "ford", "wall"],
            ["wall", "ford", "ford", "ford", "wall"],
            ["water", "water", "water", "water", "water"]);

    private static string[,] BridgeTerrain() =>
        TerrainGrid(
            ["cliff", "planks", "planks", "cliff"],
            ["cliff", "planks", "planks", "cliff"],
            ["cliff", "planks", "planks", "cliff"]);

    private static string[,] CornersTerrain() =>
        TerrainGrid(
            ["wall", "wall", "wall", "wall", "wall"],
            ["wall", "grass", "grass", "grass", "wall"],
            ["wall", "grass", "grass", "grass", "wall"],
            ["wall", "wall", "wall", "wall", "wall"]);

    private static string[,] BrokenTerrain() =>
        TerrainGrid(
            ["wall", "grass", "grass", "wall"],
            ["wall", "grass", "grass", "wall"],
            ["wall", "grass", "grass", "wall"]);

    /// <summary>Builds a terrain grid indexed <c>[y, x]</c> from one array of terrain ids per row.</summary>
    private static string[,] TerrainGrid(params string[][] rows)
    {
        var grid = new string[rows.Length, rows[0].Length];
        for (var y = 0; y < rows.Length; y++)
        {
            for (var x = 0; x < rows[y].Length; x++)
            {
                grid[y, x] = rows[y][x];
            }
        }

        return grid;
    }

    private static UnitPlacement Placement(string id, string characterName, int x, int y, params string[] itemIds) => new(id, characterName, new Position(x, y), itemIds);

    private static void AssertUnitAt(BattleMap map, string unitId, string characterName, int x, int y)
    {
        var position = new Position(x, y);
        var unit = Assert.IsType<Unit>(map.UnitAt(position));
        Assert.Equal(unitId, unit.Id);
        Assert.Equal(characterName, unit.Character.Name);
        Assert.Equal(position, map.PositionOf(unitId));
    }

    private static void AssertCarries(Unit unit, string[] expectedItemIds) => Assert.Equal(expectedItemIds, unit.Character.Inventory.Select(item => item.Id));
}
