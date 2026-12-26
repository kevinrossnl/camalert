// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Media;
using Avalonia.Threading;
using CamAlert.Desktop.Core;

namespace CamAlert.Desktop;

/// <summary>What one alert window shows.</summary>
/// <param name="Kind">window, notification or mosaic</param>
/// <param name="Cameras">the cameras (go2rtc stream names) and where their pictures come from</param>
/// <param name="Title">the title bar text (priority word in front)</param>
/// <param name="Colour">the priority colour of the frame, or ""</param>
/// <param name="Flash">the frame blinks</param>
/// <param name="Sound">live sound (live view) or none (photo window)</param>
/// <param name="Diagnostics">the diagnostics line on (test alert)</param>
public sealed record AlertSpec(string Kind, IReadOnlyList<(PictureSources Src, string Title)> Cameras, string Title,
                               string Colour, bool Flash, bool Sound, bool Diagnostics);

/// <summary>One alert window: a camera, several cameras, a notification or the mosaic.</summary>
public partial class AlertWindow : Window
{
    private readonly List<CameraTile> _tiles = [];
    private bool _closedByApp;
    private DispatcherTimer? _diagTimer;

    /// <summary>The user closed it (close button, Escape).</summary>
    public event Action? UserClosed;

    public AlertSpec Spec { get; }

    public AlertWindow() : this(new AlertSpec("window", [], "CamAlert", "", false, false, false), s => s, new HttpClient(),
                                new HashSet<string>())
    {
    }

    internal AlertWindow(AlertSpec spec, Func<string, string> t, HttpClient http, ISet<string> streamless)
    {
        Spec = spec;
        InitializeComponent();
        TitleText.Text = spec.Title;
        Title = spec.Title.Length > 0 ? spec.Title + " - CamAlert" : "CamAlert";
        ToolTip.SetTip(CloseButton, t("Close"));
        ToolTip.SetTip(DiagButton, t("Diagnostics"));
        if (spec.Colour.Length > 0 && Color.TryParse(spec.Colour, out var c))
        {
            Frame.BorderBrush = new SolidColorBrush(c);
            if (spec.Flash) Blink(c);
        }
        var many = spec.Cameras.Count > 1;
        if (spec.Kind == "mosaic")
        {
            // the title bar stays: without its close button nobody could leave the full-screen mosaic (#174)
            Frame.BorderThickness = new Thickness(0);
        }
        var n = spec.Cameras.Count;
        Tiles.Columns = n <= 1 ? 1 : n <= 4 ? 2 : 3;
        foreach (var (src, title) in spec.Cameras)
        {
            var tile = new CameraTile(src, many ? title : null, t, http, spec.Sound, spec.Kind == "notification", streamless)
            {
                Margin = many ? new Thickness(1) : new Thickness(0),
            };
            _tiles.Add(tile);
            Tiles.Children.Add(tile);
        }
        Bar.PointerPressed += (_, e) =>
        {
            if (e.GetCurrentPoint(this).Properties.IsLeftButtonPressed) BeginMoveDrag(e);
        };
        KeyDown += (_, e) =>
        {
            if (e.Key == Key.Escape) OnClose(this, new RoutedEventArgs());
            if (e.Key == Key.D) ToggleDiagnostics();
        };
        Opened += (_, _) =>
        {
            foreach (var tile in _tiles) _ = tile.Start();
        };
        if (spec.Diagnostics) ToggleDiagnostics();
    }

    private void Blink(Color c)
    {
        var on = true;
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(CoreData.Instance.FlashMs) };
        timer.Tick += (_, _) =>
        {
            on = !on;
            Frame.BorderBrush = new SolidColorBrush(on ? c : Color.Parse("#202020"));
        };
        timer.Start();
        Closed += (_, _) => timer.Stop();
    }

    private void OnDiagnostics(object? sender, RoutedEventArgs e) => ToggleDiagnostics();

    private void ToggleDiagnostics()
    {
        Diag.IsVisible = !Diag.IsVisible;
        _diagTimer?.Stop();
        if (!Diag.IsVisible) return;
        _diagTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(500) };
        _diagTimer.Tick += (_, _) => DrawDiagnostics();
        _diagTimer.Start();
        DrawDiagnostics();
    }

    private void DrawDiagnostics()
        => Diag.Text = string.Join("\n", _tiles.Select(t => t.Diagnostics())) + $"\nLibVLC {Vlc.Version}";

    /// <summary>How the pictures come, for "Copy diagnostics".</summary>
    public IEnumerable<string> DiagnosticsLines() => _tiles.Select(t => t.Diagnostics());

    private void OnClose(object? sender, RoutedEventArgs e)
    {
        if (!_closedByApp) UserClosed?.Invoke();
        CloseByApp();
    }

    /// <summary>Closes without telling the player (it asked for it).</summary>
    public void CloseByApp()
    {
        if (_closedByApp && !IsVisible) return;
        _closedByApp = true;
        foreach (var t in _tiles) t.Stop();
        _diagTimer?.Stop();
        Close();
    }
}
