namespace Anaeon.GameLogic;

/// <summary>
/// The terrain and unit positions of one battle. The whole terrain grid can be read; only the board
/// rectangle within it can hold units.
/// </summary>
public sealed class BattleMap
{
    private readonly TerrainDefinition[,] _terrain;
    private readonly Dictionary<Position, Unit> _unitByPosition;
    private readonly Dictionary<string, Unit> _unitById;

    internal BattleMap(TerrainDefinition[,] terrain, Bounds boardBounds, List<Unit> units)
    {
        _terrain = terrain;
        MapBounds = new Bounds(0, 0, terrain.GetLength(1), terrain.GetLength(0));
        BoardBounds = boardBounds;
        _unitByPosition = [];
        _unitById = new Dictionary<string, Unit>(StringComparer.Ordinal);
        foreach (var unit in units)
        {
            _unitByPosition.Add(unit.Position, unit);
            _unitById.Add(unit.Id, unit);
        }
    }

    /// <summary>The rectangle covered by the terrain grid. Its top-left corner is always (0, 0).</summary>
    public Bounds MapBounds { get; }

    /// <summary>The rectangle within <see cref="MapBounds"/> where units may be placed.</summary>
    public Bounds BoardBounds { get; }

    /// <summary>
    /// The terrain shown on a square. Every square within <see cref="MapBounds"/>, including scenery
    /// outside the board, can be read.
    /// </summary>
    /// <exception cref="ArgumentOutOfRangeException">The square is outside <see cref="MapBounds"/>.</exception>
    public TerrainDefinition TerrainAt(Position position)
    {
        if (!MapBounds.Contains(position))
        {
            throw new ArgumentOutOfRangeException(nameof(position), position, $"Position {position} is outside the map bounds {MapBounds}.");
        }

        return _terrain[position.Y, position.X];
    }

    /// <summary>
    /// The unit standing on a square, or null when the square holds no unit. Squares outside the
    /// board never hold a unit.
    /// </summary>
    public Unit? UnitAt(Position position)
    {
        return _unitByPosition.TryGetValue(position, out var unit) ? unit : null;
    }

    /// <summary>The square a unit stands on, or null when no unit on the board has that id.</summary>
    public Position? PositionOf(string unitId)
    {
        ArgumentNullException.ThrowIfNull(unitId);

        return _unitById.TryGetValue(unitId, out var unit) ? unit.Position : null;
    }
}
