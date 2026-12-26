// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
namespace CamAlert.Desktop.Core;

/// <summary>Geometry of the windows, as layout.window_geometry() and layout.grid() in the Python core (designed at
/// 1920x1080, scaled to the screen); the numbers come from core.json.</summary>
public static class Layout
{
    /// <summary>(x, y, w, h, title) of the photo window on a screen of w x h (device independent pixels).</summary>
    public static (int X, int Y, int W, int H, int Title) WindowGeometry(string position, string size, double screenW,
                                                                         double screenH, string textSize = "normal")
    {
        var d = CoreData.Instance;
        var f = screenW / 1920.0;
        var (bw, bh) = d.Sizes.TryGetValue(size, out var s) ? s : d.Sizes["medium"];
        var w = (int)(bw * f);
        var h = (int)(bh * f);
        var scale = d.TextSizes.TryGetValue(textSize, out var t) ? t : 1.0;
        var title = (int)(d.TitleSizes["normal"].Bar * f * scale);
        var margin = (int)(40 * f);
        var x = position is "top_left" or "bottom_left" ? margin : (int)screenW - w - margin;
        var y = position is "top_left" or "top_right" ? margin : (int)screenH - (h + title) - margin;
        return (x, y, w, h, title);
    }

    /// <summary>The size in pixels of a window of w x h device independent pixels at a scale (1.5 = 150 %).</summary>
    public static (int W, int H) PixelSize(double w, double h, double scale)
        => ((int)Math.Round(w * scale), (int)Math.Round(h * scale));

    /// <summary>Tiles for n cameras in a 1x1, 2x2 or 3x3 grid of 16:9 tiles, centred.</summary>
    public static List<(int X, int Y, int W, int H)> Grid(int n, int screenW, int screenH, int gap = 8)
    {
        var cols = n <= 1 ? 1 : n <= 4 ? 2 : 3;
        var rows = (n + cols - 1) / cols;
        var w = (screenW - gap * (cols + 1)) / cols;
        var h = w * 9 / 16;
        if (h * rows + gap * (rows + 1) > screenH)
        {
            h = (screenH - gap * (rows + 1)) / rows;
            w = h * 16 / 9;
        }
        var x0 = (screenW - (w * cols + gap * (cols - 1))) / 2;
        var y0 = (screenH - (h * rows + gap * (rows - 1))) / 2;
        var out_ = new List<(int, int, int, int)>();
        for (var i = 0; i < n; i++)
        {
            int r = i / cols, c = i % cols;
            out_.Add((x0 + c * (w + gap), y0 + r * (h + gap), w, h));
        }
        return out_;
    }
}
