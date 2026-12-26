// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Globalization;
using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Markup.Xaml;
using Avalonia.Platform;
using Avalonia.Threading;
using CamAlert.Desktop.Core;

namespace CamAlert.Desktop;

/// <summary>The app: notification-area icon and menu, the player, the alert windows, the settings window.</summary>
public partial class App : Application
{
    private static readonly object LogLock = new();
    private TrayIcon? _tray;
    private NativeMenuItem? _stateItem;
    private NativeMenuItem? _dndItem;
    private NativeMenuItem? _hideItem;
    private AlertWindow? _alert;
    private SettingsWindow? _settings;
    private Texts _texts = new(new Dictionary<string, Dictionary<string, string>>());
    private string _lastState = "";

    internal AppFiles Files { get; } = new(Paths.Data, Paths.Protector());
    internal HttpClient Http { get; } = new() { Timeout = TimeSpan.FromSeconds(10) };
    internal Func<string, string> T { get; private set; } = s => s;
    internal string Version => CoreData.Instance.Version;

    /// <summary>Cameras whose MJPEG stream brought nothing this session: single frames (#138).</summary>
    internal HashSet<string> Streamless { get; } = [];

    public static void Log(string line) => Write(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ") + line);

    /// <summary>A line that already has its time (the player's log).</summary>
    private static void Write(string line)
    {
        try
        {
            lock (LogLock)
            {
                Directory.CreateDirectory(Paths.Data);
                var path = Path.Combine(Paths.Data, "camalert.log");
                if (File.Exists(path) && new FileInfo(path).Length > 1024 * 1024) File.Move(path, path + ".1", true);
                File.AppendAllText(path, Report.Redact(line) + Environment.NewLine);
            }
        }
        catch (IOException)
        {
        }
    }

    public override void Initialize() => AvaloniaXamlLoader.Load(this);

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
        {
            var args = AppArgs.Parse(desktop.Args ?? []);
            StartPlayer();
            LoadTexts();
            BuildTray();
            SingleInstance.Activated += () => Dispatcher.UIThread.Post(OpenSettings);
            SingleInstance.Replaced += () => Dispatcher.UIThread.Post(() =>
            {
                Log("another version of CamAlert was started: this one ends");
                Quit();
            });
            var app = Files.LoadApp();
            if (!Json.Bool(app, "started"))
            {
                Autostart.Set(true); // first start: on (the MSIX startup task is on by itself)
                app["started"] = true;
                Files.SaveApp(app);
            }
            else if (!args.Autostart) Autostart.Refresh();
            if (args.Settings || (!args.Autostart && !Files.LoadConnection().IsSet)) OpenSettings();
            Log($"CamAlert {Version} started ({RuntimeInformationText()})");
            var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
            timer.Tick += (_, _) => UpdateState();
            timer.Start();
            if (Environment.GetEnvironmentVariable("CAMALERT_SNAPSHOT_DIR") is { Length: > 0 } snap)
                Dispatcher.UIThread.Post(() => Snapshots(snap));
        }
        base.OnFrameworkInitializationCompleted();
    }

    internal static string RuntimeInformationText()
        => $"{System.Runtime.InteropServices.RuntimeInformation.OSDescription}, .NET {Environment.Version}";

    internal void LoadTexts()
    {
        var path = Path.Combine(AppContext.BaseDirectory, "Assets", "i18n.json");
        if (File.Exists(path)) _texts = Texts.Parse(File.ReadAllText(path));
        var lang = Texts.Language(Player?.Store.Str("language"), CultureInfo.CurrentUICulture.TwoLetterISOLanguageName);
        T = _texts.For(lang);
    }

    private void BuildTray()
    {
        var menu = new NativeMenu();
        _stateItem = new NativeMenuItem($"CamAlert {Version}") { IsEnabled = false };
        var test = new NativeMenuItem(T("Test alert"));
        test.Click += (_, _) => TestAlert(null, "normal");
        _dndItem = new NativeMenuItem(T("Do not disturb")) { ToggleType = NativeMenuItemToggleType.CheckBox };
        _dndItem.Click += (_, _) => Player?.Store.Set(new JsonObject { ["dnd"] = !(Player?.Store.Bool("dnd") ?? false) });
        _hideItem = new NativeMenuItem(T("Hide camera")) { IsEnabled = false }; // also for the mosaic (#174)
        _hideItem.Click += (_, _) => Player?.Controller.Hide();
        var settings = new NativeMenuItem(T("Settings"));
        settings.Click += (_, _) => OpenSettings();
        var quit = new NativeMenuItem(T("Quit"));
        quit.Click += (_, _) => Quit();
        menu.Items.Add(_stateItem);
        menu.Items.Add(new NativeMenuItemSeparator());
        menu.Items.Add(_hideItem);
        menu.Items.Add(test);
        menu.Items.Add(_dndItem);
        menu.Items.Add(settings);
        menu.Items.Add(new NativeMenuItemSeparator());
        menu.Items.Add(quit);
        using var icon = AssetLoader.Open(new Uri("avares://CamAlert/Assets/camalert.ico"));
        _tray = new TrayIcon { Icon = new WindowIcon(icon), ToolTipText = "CamAlert", Menu = menu, IsVisible = true };
        _tray.Clicked += (_, _) => OpenSettings();
        TrayIcon.SetIcons(this, [_tray]);
        UpdateState();
    }

    /// <summary>The connection state in the tray menu and tooltip.</summary>
    private void UpdateState()
    {
        var state = LinkState;
        var text = $"{PlayerName()}: {T(Labels.State(state, Files.LoadConnection().IsMqtt))}";
        if (_stateItem is not null) _stateItem.Header = text;
        if (_tray is not null) _tray.ToolTipText = "CamAlert - " + text;
        if (_dndItem is not null) _dndItem.IsChecked = Player?.Store.Bool("dnd") ?? false;
        if (_hideItem is not null) _hideItem.IsEnabled = _alert is not null;
        if (state != _lastState) Log("connection: " + state);
        _lastState = state;
    }

    internal void OpenSettings()
    {
        if (_settings is { } open)
        {
            open.Activate();
            return;
        }
        _settings = new SettingsWindow(this);
        _settings.Closed += (_, _) => _settings = null;
        _settings.Show();
        _settings.Activate();
    }

    /// <summary>Opens an alert window on the screen the user looks at (the one with the active window).</summary>
    internal void ShowAlert(AlertSpec spec)
    {
        HideAlert();
        var w = new AlertWindow(spec, T, Http, Streamless);
        var s = Player?.Store;
        var screens = w.Screens;
        var centre = Native.ActiveWindowCentre();
        var screen = (centre is { } p ? screens.ScreenFromPoint(new PixelPoint(p.X, p.Y)) : null) ?? screens.Primary
            ?? screens.All.FirstOrDefault();
        if (screen is not null)
        {
            var scale = screen.Scaling;
            if (spec.Kind == "mosaic")
            {
                var b = screen.Bounds;
                w.Position = b.Position;
                w.Width = b.Width / scale;
                w.Height = b.Height / scale;
            }
            else
            {
                var work = screen.WorkingArea;
                var size = spec.Kind == "notification" ? "small" : s?.Str("size") ?? "medium";
                var g = Layout.WindowGeometry(s?.Str("position") ?? "top_right", size, work.Width / scale,
                                              work.Height / scale, s?.Str("text_size") ?? "normal");
                w.Width = g.W + 6;
                w.Height = g.H + 32 + 6; // the title bar and the frame
                var bottom = (s?.Str("position") ?? "") is "bottom_left" or "bottom_right";
                var margin = (int)(40 * work.Width / scale / 1920.0 * scale);
                var x = work.X + (int)(g.X * scale);
                var y = bottom ? work.Bottom - (int)(w.Height * scale) - margin : work.Y + (int)(g.Y * scale);
                w.Position = new PixelPoint(x, y);
            }
        }
        w.UserClosed += () =>
        {
            _alert = null;
            if (Player is { } pl && pl.Controller.Screen != "none") pl.Controller.Hide();
        };
        _alert = w;
        var (width, height, position) = (w.Width, w.Height, w.Position);
        w.Opened += (_, _) =>
        {
            Native.MakeOverlay(w.TryGetPlatformHandle()?.Handle ?? IntPtr.Zero);
            w.Position = position;
            Fit(w, width, height);
            Dispatcher.UIThread.Post(() => Fit(w, width, height), DispatcherPriority.Background);
        };
        w.ScalingChanged += (_, _) => Dispatcher.UIThread.Post(() => Fit(w, width, height), DispatcherPriority.Background);
        w.Show();
    }

    /// <summary>Windows: the window gets its size in the pixels of the monitor it is on. It is made at the scale of
    /// another monitor when the scales differ and kept that size, so the buttons (right) and the diagnostics (below)
    /// fell off (#173).</summary>
    private void Fit(AlertWindow w, double width, double height)
    {
        if (!ReferenceEquals(w, _alert)) return;
        var size = Layout.PixelSize(width, height, w.RenderScaling);
        if (Native.FitClient(w.TryGetPlatformHandle()?.Handle ?? IntPtr.Zero, size.W, size.H) is { } old)
            Log($"alert window: {old.W}x{old.H} -> {size.W}x{size.H} pixels (scale {w.RenderScaling})");
    }

    internal void HideAlert()
    {
        var a = _alert;
        _alert = null;
        a?.CloseByApp();
    }

    internal IEnumerable<string> AlertDiagnostics() => _alert?.DiagnosticsLines() ?? [];

    internal void Quit()
    {
        HideAlert();
        Player?.Stop();
        _tray?.Dispose();
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime d) d.Shutdown();
    }
}
