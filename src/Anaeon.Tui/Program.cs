using Spectre.Tui;

namespace Anaeon.Tui;

internal static class Program
{
    private static int Main()
    {
        using var cancellation = new CancellationTokenSource();
        void handler(object? _, ConsoleCancelEventArgs args)
        {
            args.Cancel = true;
            cancellation.Cancel();
        }
        Console.CancelKeyPress += handler;
        try
        {
            return TuiRunner.Run(
                !Console.IsInputRedirected && !Console.IsOutputRedirected,
                () => new RestoringTerminal(Terminal.Create()),
                () => Console.KeyAvailable ? Console.ReadKey(intercept: true).Key : null,
                token => token.WaitHandle.WaitOne(TimeSpan.FromMilliseconds(50)),
                Console.Error,
                cancellation.Token);
        }
        finally
        {
            Console.CancelKeyPress -= handler;
        }
    }

    private sealed class RestoringTerminal(ITerminal terminal) : ITerminal
    {
        public void Clear() => terminal.Clear();
        public Size GetSize() => terminal.GetSize();
        public void MoveTo(int x, int y) => terminal.MoveTo(x, y);
        public void Write(Cell cell) => terminal.Write(cell);
        public void Flush() => terminal.Flush();
        public void HideCursor() => terminal.HideCursor();
        public void ShowCursor(Position? position) => terminal.ShowCursor(position);

        public void Dispose()
        {
            try
            {
                terminal.Dispose();
            }
            finally
            {
                Console.Write("\u001b[0m");
                Console.Out.Flush();
            }
        }
    }
}
