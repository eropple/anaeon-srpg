using System.Reflection;
using Xunit;

namespace Anaeon.GameLogic.Tests;

public sealed class FoundationSmokeTests
{
    [Fact]
    public void GameLogicProjectReferenceCanBeLoaded()
    {
        var assembly = Assembly.Load("Anaeon.GameLogic");

        Assert.Equal("Anaeon.GameLogic", assembly.GetName().Name);
    }
}
