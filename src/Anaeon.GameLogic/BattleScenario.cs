namespace Anaeon.GameLogic;

/// <summary>
/// The definition of one battle before it starts: a rectangular terrain grid, the offset rectangle
/// of playable squares within it, and the units placed on that board. The terrain grid is indexed
/// by row then column, as <c>Terrain[y, x]</c>.
/// </summary>
public sealed record BattleScenario(string Name, string[,] Terrain, Bounds BoardBounds, IReadOnlyList<UnitPlacement> Units);
