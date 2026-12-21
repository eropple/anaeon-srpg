namespace Anaeon.GameLogic;

/// <summary>A unit on the board: the character it represents and the square it stands on.</summary>
public sealed class Unit
{
    internal Unit(string id, Character character, Position position)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(id);

        Id = id;
        Character = character ?? throw new ArgumentNullException(nameof(character));
        Position = position;
    }

    public string Id { get; }

    public Character Character { get; }

    public Position Position { get; }
}
