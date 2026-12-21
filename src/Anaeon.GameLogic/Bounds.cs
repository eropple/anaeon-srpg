namespace Anaeon.GameLogic;

/// <summary>
/// A rectangle of squares. X and Y give its top-left corner; Width and Height give its size.
/// </summary>
public readonly record struct Bounds(int X, int Y, int Width, int Height)
{
    /// <summary>Whether the rectangle includes the given square.</summary>
    public bool Contains(Position position)
    {
        var withinColumns = position.X >= X && position.X < X + Width;
        var withinRows = position.Y >= Y && position.Y < Y + Height;
        return withinColumns && withinRows;
    }
}
