using Spectre.Console;
using Spectre.Tui;

namespace Anaeon.Tui;

public static class WelcomeFrame
{
    public static void Draw(RenderContext context)
    {
        var width = context.Viewport.Width;
        var height = context.Viewport.Height;
        if (width <= 0 || height <= 0)
        {
            return;
        }

        var accent = new Style(foreground: new Color(240, 195, 100), background: new Color(35, 50, 90));
        if (width < 25 || height < 8)
        {
            context.SetString(0, 0, "Anaeon", accent, width);
            return;
        }

        context.SetString(2, 1, " ANAEON ", accent, width - 2);
        context.SetString(2, 3, "Development client", new Style(foreground: new Color(120, 210, 220)), width - 2);
        context.SetString(2, 5, $"Terminal: {width} x {height}", maxWidth: width - 2);
        context.SetString(2, 6, "Q / Escape to exit", maxWidth: width - 2);
    }
}
