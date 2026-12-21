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

    [Fact]
    public void GameLogicAssembly_TargetsNet8()
    {
        var assembly = Assembly.Load("Anaeon.GameLogic");
        var targetFramework = assembly.GetCustomAttribute<System.Runtime.Versioning.TargetFrameworkAttribute>();

        Assert.Equal(".NETCoreApp,Version=v8.0", targetFramework?.FrameworkName);
    }
}
