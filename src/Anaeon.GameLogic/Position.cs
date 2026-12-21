namespace Anaeon.GameLogic;

/// <summary>
/// A square on a battle map. X counts columns from the left edge and Y counts rows from the top edge.
/// </summary>
public readonly record struct Position(int X, int Y)
{
    public override string ToString() => $"({X}, {Y})";
}
