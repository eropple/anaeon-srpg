namespace Anaeon.GameLogic;

/// <summary>The character a unit represents, with the items it carries.</summary>
public sealed class Character
{
    internal Character(string name, List<ItemDefinition> inventory)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(name);

        List<ItemDefinition> carriedItems = [.. inventory];
        Name = name;
        Inventory = carriedItems.AsReadOnly();
    }

    public string Name { get; }

    /// <summary>The items the character carries, in the order the scenario listed them.</summary>
    public IReadOnlyList<ItemDefinition> Inventory { get; }
}
