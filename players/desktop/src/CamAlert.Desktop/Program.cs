// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using Avalonia;

namespace CamAlert.Desktop;

internal static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        using var single = SingleInstance.Acquire(args);
        if (single is null) return 0; // the running app opens its settings instead
        return BuildAvaloniaApp().StartWithClassicDesktopLifetime(args, Avalonia.Controls.ShutdownMode.OnExplicitShutdown);
    }

    public static AppBuilder BuildAvaloniaApp()
        => AppBuilder.Configure<App>().UsePlatformDetect().WithInterFont().LogToTrace()
            // X11 window class: the desktop entry's StartupWMClass and a KDE window rule match it (#145)
            .With(new X11PlatformOptions { WmClass = "CamAlert" });
}
