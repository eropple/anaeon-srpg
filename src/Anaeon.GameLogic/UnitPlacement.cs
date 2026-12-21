namespace Anaeon.GameLogic;

/// <summary>
/// Where a scenario starts one unit, which character the unit represents, and the ids of the items
/// that character carries into the battle.
/// </summary>
public sealed record UnitPlacement(string Id, string CharacterName, Position Position, IReadOnlyList<string> ItemIds);
