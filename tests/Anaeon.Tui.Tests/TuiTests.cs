using System.Text;
using Spectre.Console;
using Spectre.Tui;
using Xunit;

namespace Anaeon.Tui.Tests;

public sealed class WelcomeFrameTests
{
    [Fact]
    public void DrawShowsTitleDimensionsAndExactAccentColors()
    {
        var terminal = new FakeTerminal(40, 10);
        var renderer = new Renderer(terminal);
        renderer.NoTargetFps();

        renderer.Draw((context, _) => WelcomeFrame.Draw(context));

        var frame = Assert.Single(terminal.Frames);
        Assert.Equal(" ANAEON", frame.TextAt(2, 1));
        Assert.Equal("Development client", frame.TextAt(2, 3));
        Assert.Equal("Terminal: 40 x 10", frame.TextAt(2, 5));
        Assert.Equal("Q / Escape to exit", frame.TextAt(2, 6));
        Assert.Equal(new Color(240, 195, 100), frame.CellAt(2, 1).Foreground);
        Assert.Equal(new Color(35, 50, 90), frame.CellAt(2, 1).Background);
        Assert.Equal(new Color(120, 210, 220), frame.CellAt(2, 3).Foreground);
    }

    [Theory]
    [InlineData(1, 1)]
    [InlineData(25, 8)]
    [InlineData(80, 24)]
    [InlineData(120, 40)]
    [InlineData(0, 0)]
    public void DrawFitsViewport(int width, int height)
    {
        var terminal = new FakeTerminal(width, height);
        var renderer = new Renderer(terminal);
        renderer.NoTargetFps();

        renderer.Draw((context, _) => WelcomeFrame.Draw(context));

        var frame = Assert.Single(terminal.Frames);
        Assert.All(frame.Cells, row => Assert.Equal(width, row.Length));
        Assert.Equal(height, frame.Cells.Length);
        if (width > 0 && height > 0)
        {
            Assert.Equal(width < 25 || height < 8 ? "Anaeon"[..Math.Min(width, 6)] : "", frame.TextAt(0, 0));
        }
    }

    [Fact]
    public void ResizeShrinksAndGrowsWithoutStaleScreenContent()
    {
        var terminal = new FakeTerminal(40, 10);
        var renderer = new Renderer(terminal);
        renderer.NoTargetFps();

        renderer.Draw((context, _) => WelcomeFrame.Draw(context));
        terminal.Resize(10, 4);
        renderer.Draw((context, _) => WelcomeFrame.Draw(context));
        terminal.Resize(50, 12);
        renderer.Draw((context, _) => WelcomeFrame.Draw(context));

        Assert.Equal(2, terminal.ClearCount);
        Assert.Equal("Terminal: 40 x 10", terminal.Frames[0].TextAt(2, 5));
        Assert.Equal("Anaeon", terminal.Frames[1].TextAt(0, 0));
        Assert.Equal("Terminal: 50 x 12", terminal.Frames[2].TextAt(2, 5));
        Assert.Equal("Development client", terminal.Frames[2].TextAt(2, 3));
    }
}

public sealed class TuiRunnerTests
{
    [Theory]
    [InlineData(ConsoleKey.Q)]
    [InlineData(ConsoleKey.Escape)]
    public void ExitKeyStopsAfterDrawingAndReadingOneKey(ConsoleKey key)
    {
        var terminal = new FakeTerminal(40, 10);
        var reads = 0;
        var paces = 0;

        var result = TuiRunner.Run(true, () => terminal, () =>
        {
            reads++;
            return key;
        }, _ => paces++, TextWriter.Null, CancellationToken.None);

        Assert.Equal(0, result);
        Assert.Single(terminal.Frames);
        Assert.Equal(1, reads);
        Assert.Equal(0, paces);
        Assert.True(terminal.IsDisposed);
    }

    [Fact]
    public void IdleLoopRendersTinyAndRestoredSizesWithoutKeyInput()
    {
        using var cancellation = new CancellationTokenSource();
        var terminal = new FakeTerminal(40, 10);
        var reads = 0;
        var paces = 0;

        var result = TuiRunner.Run(true, () => terminal, () =>
        {
            reads++;
            return null;
        }, _ =>
        {
            paces++;
            if (paces == 1)
            {
                terminal.Resize(10, 4);
            }
            else if (paces == 2)
            {
                terminal.Resize(50, 12);
            }
            else
            {
                cancellation.Cancel();
            }
        }, TextWriter.Null, cancellation.Token);

        Assert.Equal(0, result);
        Assert.Equal(3, terminal.Frames.Count);
        Assert.Equal("Terminal: 40 x 10", terminal.Frames[0].TextAt(2, 5));
        Assert.Equal("Anaeon", terminal.Frames[1].TextAt(0, 0));
        Assert.Equal("Terminal: 50 x 12", terminal.Frames[2].TextAt(2, 5));
        Assert.Equal(2, terminal.ClearCount);
        Assert.Equal(3, reads);
        Assert.True(cancellation.IsCancellationRequested);
        Assert.True(terminal.IsDisposed);
    }

    [Fact]
    public void CancellationReturnsSuccessAfterDisposal()
    {
        using var cancellation = new CancellationTokenSource();
        var terminal = new FakeTerminal(40, 10);

        var result = TuiRunner.Run(true, () => terminal, () => null, _ => cancellation.Cancel(), TextWriter.Null, cancellation.Token);

        Assert.Equal(0, result);
        Assert.Single(terminal.Frames);
        Assert.True(terminal.IsDisposed);
    }

    [Fact]
    public void RedirectedOutputDoesNotCreateTerminal()
    {
        var diagnostics = new StringWriter();
        var created = false;

        var result = TuiRunner.Run(false, () =>
        {
            created = true;
            return new FakeTerminal(40, 10);
        }, () => null, _ => { }, diagnostics, CancellationToken.None);

        Assert.Equal(1, result);
        Assert.False(created);
        Assert.Contains("interactive terminal", diagnostics.ToString());
    }

    [Fact]
    public void DrawFailureDisposesTerminalBeforeWritingDiagnostic()
    {
        var terminal = new FakeTerminal(40, 10) { WriteFailure = new InvalidOperationException("draw failed") };
        var diagnostics = new DisposalObservingWriter(() => terminal.IsDisposed);

        var result = TuiRunner.Run(true, () => terminal, () => null, _ => { }, diagnostics, CancellationToken.None);

        Assert.Equal(1, result);
        Assert.True(terminal.IsDisposed);
        Assert.True(diagnostics.WasWrittenAfterDisposal);
        Assert.Contains("draw failed", diagnostics.ToString());
    }
}

internal sealed class FakeTerminal(int width, int height) : ITerminal
{
    private Cell[][] _cells = CreateCells(width, height);
    private int _cursorX;
    private int _cursorY;
    private int _width = width;
    private int _height = height;

    public List<FrameSnapshot> Frames { get; } = [];
    public Exception? WriteFailure { get; init; }
    public int ClearCount { get; private set; }
    public bool IsDisposed { get; private set; }

    public void Clear()
    {
        ClearCount++;
        _cells = CreateCells(_width, _height);
    }

    public Size GetSize() => new(_width, _height);

    public void Resize(int newWidth, int newHeight)
    {
        var resizedCells = CreateCells(newWidth, newHeight);
        for (var y = 0; y < Math.Min(_height, newHeight); y++)
        {
            Array.Copy(_cells[y], resizedCells[y], Math.Min(_width, newWidth));
        }

        _width = newWidth;
        _height = newHeight;
        _cells = resizedCells;
    }

    public void MoveTo(int x, int y)
    {
        if (x < 0 || x >= _width || y < 0 || y >= _height)
        {
            throw new ArgumentOutOfRangeException(nameof(x), $"Position ({x}, {y}) is outside the terminal.");
        }

        _cursorX = x;
        _cursorY = y;
    }

    public void Write(Cell cell)
    {
        if (WriteFailure is not null)
        {
            throw WriteFailure;
        }

        if (_cursorX < 0 || _cursorX >= _width || _cursorY < 0 || _cursorY >= _height)
        {
            throw new ArgumentOutOfRangeException(nameof(cell), $"Position ({_cursorX}, {_cursorY}) is outside the terminal.");
        }

        _cells[_cursorY][_cursorX] = cell.Clone();
        _cursorX++;
    }

    public void Flush()
    {
        Frames.Add(new FrameSnapshot([.. _cells.Select(row => row.Select(cell => cell.Clone()).ToArray())]));
    }

    public void HideCursor() { }
    public void ShowCursor(Position? position) { }
    public void Dispose() => IsDisposed = true;

    private static Cell[][] CreateCells(int width, int height) =>
        [.. Enumerable.Range(0, height).Select(_ => Enumerable.Range(0, width).Select(_ => new Cell()).ToArray())];
}

internal sealed class FrameSnapshot(Cell[][] cells)
{
    public Cell[][] Cells { get; } = cells;
    public Cell CellAt(int x, int y) => Cells[y][x];

    public string TextAt(int x, int y)
    {
        var lastColumn = Array.FindLastIndex(Cells[y], cell => cell.Symbol != " ");
        var text = new StringBuilder();
        for (var column = x; column <= lastColumn; column++)
        {
            text.Append(Cells[y][column].Symbol);
        }

        return text.ToString();
    }
}

internal sealed class DisposalObservingWriter(Func<bool> isDisposed) : StringWriter
{
    public bool WasWrittenAfterDisposal { get; private set; }

    public override void WriteLine(string? value)
    {
        WasWrittenAfterDisposal = isDisposed();
        base.WriteLine(value);
    }
}
