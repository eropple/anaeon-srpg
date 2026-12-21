using Spectre.Tui;

namespace Anaeon.Tui;

public static class TuiRunner
{
    public static int Run(
        bool interactive,
        Func<ITerminal> createTerminal,
        Func<ConsoleKey?> readKey,
        Action<CancellationToken> pace,
        TextWriter diagnostics,
        CancellationToken cancellationToken)
    {
        if (!interactive)
        {
            diagnostics.WriteLine("Anaeon TUI requires an interactive terminal for input and output.");
            return 1;
        }

        try
        {
            using var terminal = createTerminal();
            var renderer = new Renderer(terminal);
            renderer.NoTargetFps();
            while (!cancellationToken.IsCancellationRequested)
            {
                renderer.Draw((context, _) => WelcomeFrame.Draw(context));
                var key = readKey();
                if (key is ConsoleKey.Q or ConsoleKey.Escape)
                {
                    break;
                }

                pace(cancellationToken);
            }

            return 0;
        }
        catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
        {
            return 0;
        }
        catch (Exception exception)
        {
            diagnostics.WriteLine($"Anaeon TUI: {exception.Message}");
            return 1;
        }
    }
}
