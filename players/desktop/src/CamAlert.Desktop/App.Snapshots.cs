// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media.Imaging;
using Avalonia.Threading;

namespace CamAlert.Desktop;

/// <summary>
/// Development only: with CAMALERT_SNAPSHOT_DIR set the app opens its settings window and a test alert, saves
/// pictures of both there (for the docs and to check the layout on a CI runner under Xvfb) and quits. Use demo
/// cameras only (docs/dev/screenshots.md).
/// </summary>
public partial class App
{
    private async void Snapshots(string dir)
    {
        Directory.CreateDirectory(dir);
        OpenSettings();
        await Task.Delay(2500);
        if (_settings is { } s) Save(s, Path.Combine(dir, "settings.png"));
        if (_settings is { } end)
        {
            end.ScrollToEnd();
            await Task.Delay(500);
            Save(end, Path.Combine(dir, "settings-end.png"));
        }
        TestAlert(null, "high");
        await Task.Delay(Environment.GetEnvironmentVariable("CAMALERT_SNAPSHOT_WAIT") is { } w && int.TryParse(w, out var ms) ? ms : 9000);
        if (_alert is { } a) Save(a, Path.Combine(dir, "alert.png"));
        Quit();
    }

    private static void Save(Window w, string path)
    {
        var size = new PixelSize((int)w.Bounds.Width, (int)w.Bounds.Height);
        using var rtb = new RenderTargetBitmap(size);
        rtb.Render(w);
        rtb.Save(path);
        Log("snapshot " + Path.GetFileName(path) + " " + size);
    }
}
