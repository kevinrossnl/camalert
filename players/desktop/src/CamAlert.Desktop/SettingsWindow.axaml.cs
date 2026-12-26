// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Diagnostics;
using System.Text.Json.Nodes;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using CamAlert.Desktop.Core;

namespace CamAlert.Desktop;

/// <summary>
/// The settings window: the connection (secrets encrypted), the player settings (the same schema as every player),
/// start with the computer, a test alert, diagnostics and Report a problem. Only fields the user changed are saved,
/// so settings Home Assistant sent meanwhile are never overwritten.
/// </summary>
public partial class SettingsWindow : Window
{
    private static readonly string[] Choices = ["position", "size", "text_size", "chime"];
    private readonly App _app;
    private readonly Func<string, string> _t;
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(2) };
    private JsonObject _shown = new();
    private bool _tokenRemoved;
    private bool _tokenSaved;
    private bool _autostartShown;
    private PlayerReport? _report;

    public SettingsWindow() : this((App)Avalonia.Application.Current!)
    {
    }

    internal SettingsWindow(App app)
    {
        _app = app;
        _t = app.T;
        InitializeComponent();
        Translate();
        _timer.Tick += (_, _) => ShowState();
        Opened += async (_, _) =>
        {
            Load();
            _timer.Start();
            await FillTestCameras();
        };
        Closed += (_, _) => _timer.Stop();
    }

    /// <summary>For the snapshots: the last texts must be readable (#175).</summary>
    internal void ScrollToEnd() => Scroll.ScrollToEnd();

    private void Translate()
    {
        var t = _t;
        Title = "CamAlert - " + t("Settings");
        ConnectionHeader.Text = t("Connection");
        Mode.ItemsSource = new[] { new ComboBoxItem { Content = t("Home Assistant"), Tag = "ha" },
                                   new ComboBoxItem { Content = t("MQTT broker over WebSocket"), Tag = "mqtt" } };
        UrlLabel.Text = t("Home Assistant address");
        TokenLabel.Text = t("Access token instead (advanced)");
        SignInButton.Content = t("Sign in with Home Assistant");
        SignOutButton.Content = t("Sign out");
        SignInHelp.Text = t("Opens the login page of your Home Assistant in your browser; CamAlert then stays signed in. Preferably use a separate user that is not an administrator.");
        TokenNote.Text = t("A token is saved. Leave the field empty to keep it.");
        TokenRemove.Content = t("Remove token");
        TokenHelp.Text = t("Create a long-lived access token in your Home Assistant profile, preferably for a separate user that is not an administrator.");
        MqttUrlLabel.Text = t("WebSocket address of the MQTT broker");
        MqttUserLabel.Text = t("MQTT user");
        MqttPasswordLabel.Text = t("MQTT password");
        SettingsHeader.Text = t("Settings");
        NameLabel.Text = t("Name");
        ServerLabel.Text = t("go2rtc address");
        RtspLabel.Text = t("go2rtc RTSP port");
        Go2rtcTest.Content = t("Test go2rtc");
        CameraLabel.Text = t("Default camera");
        DurationLabel.Text = t("Duration (seconds)");
        PositionLabel.Text = t("Window position");
        SizeLabel.Text = t("Window size");
        TextSizeLabel.Text = t("Text size");
        ChimeLabel.Text = t("Doorbell chime");
        LanguageLabel.Text = t("Language");
        Dnd.Content = t("Do not disturb");
        StartWithComputer.Content = t(OperatingSystem.IsWindows() ? "Start with Windows" : "Start when I sign in");
        StartHelp.Text = t("Switch it in Windows: Settings › Apps › Startup.");
        TestHeader.Text = t("Test alert");
        TestAlert.Content = t("Test alert");
        TestPriority.ItemsSource = new[] { "normal", "high", "alarm" }
            .Select(p => new ComboBoxItem { Content = t(Labels.Choice("priority", p)), Tag = p }).ToList();
        TestPriority.SelectedIndex = 0;
        HelpHeader.Text = t("Help");
        CopyDiagnostics.Content = t("Copy diagnostics");
        ReportOpen.Content = t("Report a problem");
        ReportSave.Content = t("Save the report");
        AddHelp.Text = t("Add this player in Home Assistant under Settings › Devices & services: it is listed as discovered.");
        SaveButton.Content = t("Save");
        CloseButton.Content = t("Close");
    }

    private void Load()
    {
        var c = _app.Files.LoadConnection();
        Mode.SelectedIndex = c.IsMqtt ? 1 : 0;
        Url.Text = c.Url;
        _tokenSaved = c.Token.Length > 0;
        TokenSaved.IsVisible = _tokenSaved && !c.IsMqtt;
        ShowSignIn(c);
        MqttUrl.Text = c.MqttUrl;
        MqttUser.Text = c.MqttUser;
        VersionText.Text = $"CamAlert {_app.Version} · LibVLC {Vlc.Version} · {App.RuntimeInformationText()}";
        Fill(_app.PlayerSettings(), _app.PlayerStoredName());
        _autostartShown = Autostart.IsOn();
        StartWithComputer.IsChecked = _autostartShown;
        StartWithComputer.IsEnabled = !Autostart.ManagedByWindows;
        StartHelp.IsVisible = Autostart.ManagedByWindows;
        ShowState();
    }

    private void Fill(JsonObject s, string name)
    {
        var d = CoreData.Instance;
        foreach (var key in Choices)
        {
            var box = Box(key);
            box.ItemsSource = d.Choices(key).Select(v => new ComboBoxItem { Content = _t(Labels.Choice(key, v)), Tag = v }).ToList();
            Select(box, Json.Str(s, key));
        }
        LanguageBox.ItemsSource = d.Choices("language").Select(v => new ComboBoxItem
        {
            Content = v == "system" ? _t("System language") : d.LanguageNames.GetValueOrDefault(v, v), Tag = v,
        }).ToList();
        Select(LanguageBox, Json.Str(s, "language"));
        PlayerName.Text = name;
        Server.Text = Json.Str(s, "server");
        RtspPort.Text = ((int)Json.Num(s, "rtsp_port", 8554)).ToString();
        Camera.Text = Json.Str(s, "camera");
        Duration.Value = (decimal)Json.Num(s, "duration", 30);
        Dnd.IsChecked = Json.Bool(s, "dnd");
        _shown = Values();
    }

    private ComboBox Box(string key) => key switch
    {
        "position" => PositionBox,
        "size" => SizeBox,
        "text_size" => TextSize,
        "chime" => Chime,
        _ => LanguageBox,
    };

    private static void Select(ComboBox box, string value)
    {
        if (box.ItemsSource is not IEnumerable<ComboBoxItem> items) return;
        box.SelectedItem = items.FirstOrDefault(i => (string?)i.Tag == value) ?? items.FirstOrDefault();
    }

    private static string Selected(ComboBox box) => (box.SelectedItem as ComboBoxItem)?.Tag as string ?? "";

    /// <summary>The player settings as the form shows them.</summary>
    private JsonObject Values()
    {
        var o = new JsonObject
        {
            ["server"] = (Server.Text ?? "").Trim(),
            ["rtsp_port"] = int.TryParse((RtspPort.Text ?? "").Trim(), out var port) ? port : 8554,
            ["camera"] = (Camera.Text ?? "").Trim(),
            ["duration"] = (int)(Duration.Value ?? 30),
            ["language"] = Selected(LanguageBox),
            ["dnd"] = Dnd.IsChecked == true,
            ["name"] = (PlayerName.Text ?? "").Trim(),
        };
        foreach (var key in Choices) o[key] = Selected(Box(key));
        return o;
    }

    private void OnModeChanged(object? sender, SelectionChangedEventArgs e)
    {
        var mqtt = Selected(Mode) == "mqtt";
        foreach (var c in new Control[] { UrlLabel, Url, SignInRow, SignInHelp, TokenLabel, Token, TokenHelp }) Show(c, !mqtt);
        foreach (var c in new Control[] { MqttUrlLabel, MqttUrl, MqttUserLabel, MqttUser, MqttPasswordLabel, MqttPassword })
            Show(c, mqtt);
        TokenSaved.IsVisible = !mqtt && _tokenSaved;
    }

    private static void Show(Control c, bool on)
    {
        if (c.IsVisible == on) return;
        c.IsVisible = on;
        c.InvalidateMeasure();
    }

    private void ShowSignIn(Connection c)
    {
        SignOutButton.IsVisible = c.SignedIn;
        SignInState.Text = c.SignedIn ? _t("Signed in with Home Assistant.") : "";
    }

    /// <summary>Sign in with Home Assistant (#136): its login page in the browser, then CamAlert stays signed in.</summary>
    private async void OnSignIn(object? sender, RoutedEventArgs e)
    {
        var url = Connection.NormalizeHaUrl(Url.Text);
        if (url is null)
        {
            SaveState.Text = _t("Check the Home Assistant address, for example http://192.168.1.20:8123");
            return;
        }
        SignInButton.IsEnabled = false;
        SaveState.Text = ""; // the message of an earlier attempt (#171)
        SignInState.Text = _t("Signing in...");
        try
        {
            await _app.SignInWithHomeAssistant(url);
            ShowSignIn(_app.Files.LoadConnection());
            _tokenSaved = false;
            TokenSaved.IsVisible = false;
            Mode.SelectedIndex = 0;
            ShowState();
        }
        catch (Exception ex)
        {
            App.Log("sign-in: " + ex.Message);
            SignInState.Text = _t("Sign-in failed");
        }
        finally
        {
            SignInButton.IsEnabled = true;
        }
    }

    private async void OnSignOut(object? sender, RoutedEventArgs e)
    {
        await _app.SignOut();
        ShowSignIn(_app.Files.LoadConnection());
        ShowState();
    }

    private void OnRemoveToken(object? sender, RoutedEventArgs e)
    {
        _tokenRemoved = true;
        _tokenSaved = false;
        TokenSaved.IsVisible = false;
    }

    private void OnSave(object? sender, RoutedEventArgs e)
    {
        try
        {
            if (!SaveConnection()) return;
            var now = Values();
            var changed = new JsonObject();
            foreach (var (k, v) in now)
            {
                if (k != "name" && v?.ToJsonString() != _shown[k]?.ToJsonString()) changed[k] = v?.DeepClone();
            }
            var name = Json.Str(now, "name");
            _app.SetPlayerSettings(changed, name != Json.Str(_shown, "name") ? name : null);
            Fill(_app.PlayerSettings(), _app.PlayerStoredName());
            if (StartWithComputer.IsChecked != _autostartShown)
            {
                _autostartShown = Autostart.Set(StartWithComputer.IsChecked == true);
                StartWithComputer.IsChecked = _autostartShown;
            }
            SaveState.Text = _t("Saved");
            ShowState();
        }
        catch (Exception ex)
        {
            App.Log("save: " + ex.Message);
            SaveState.Text = _t("Not saved");
        }
    }

    /// <summary>Stores the connection when it changed and connects again; false when an address is wrong.</summary>
    private bool SaveConnection()
    {
        var old = _app.Files.LoadConnection();
        var mqtt = Selected(Mode) == "mqtt";
        var url = (Url.Text ?? "").Trim();
        var mqttUrl = (MqttUrl.Text ?? "").Trim();
        if (url.Length > 0)
        {
            if (Connection.NormalizeHaUrl(url) is not { } u)
            {
                SaveState.Text = _t("Check the Home Assistant address, for example http://192.168.1.20:8123");
                return false;
            }
            url = u;
        }
        if (mqttUrl.Length > 0)
        {
            if (Connection.NormalizeMqttUrl(mqttUrl) is not { } u)
            {
                SaveState.Text = _t("Check the WebSocket address of the MQTT broker, for example ws://192.168.1.20:1884/mqtt");
                return false;
            }
            mqttUrl = u;
        }
        var typed = (Token.Text ?? "").Trim();
        var token = typed.Length > 0 ? typed : _tokenRemoved ? "" : old.Token;
        var password = (MqttPassword.Text ?? "").Length > 0 ? MqttPassword.Text! : old.MqttPassword;
        var keepSignIn = typed.Length == 0 && url == old.Url; // a pasted token or another Home Assistant ends the sign-in
        var next = new Connection(mqtt ? "mqtt" : "ha", url, token, mqttUrl, (MqttUser.Text ?? "").Trim(), password,
                                  keepSignIn ? old.ClientId : "", keepSignIn ? old.RefreshToken : "");
        Token.Text = "";
        MqttPassword.Text = "";
        _tokenRemoved = false;
        _tokenSaved = next.Token.Length > 0;
        TokenSaved.IsVisible = _tokenSaved && !next.IsMqtt;
        Url.Text = next.Url;
        MqttUrl.Text = next.MqttUrl;
        if (old.SignedIn && !next.SignedIn) _ = SignIn.Revoke(_app.Http, old.Url, old.RefreshToken);
        if (next == old && _app.LinkState is "connected" or "connecting") return true;
        _app.Files.SaveConnection(next);
        _app.Reconnect();
        return true;
    }

    private void ShowState()
    {
        var state = _app.LinkState;
        var mqtt = _app.Files.LoadConnection().IsMqtt;
        StateText.Text = $"{_app.PlayerName()}: {_t(Labels.State(state, mqtt))}";
        Paint(StateBox, StateDot, Labels.StateLevel(state));
    }

    private static void Paint(Border box, Avalonia.Controls.Shapes.Ellipse? dot, Labels.Level level)
    {
        var c = level switch
        {
            Labels.Level.Ok => Color.FromRgb(0x2E, 0x7D, 0x32),
            Labels.Level.Warn => Color.FromRgb(0xE6, 0x9F, 0x00),
            _ => Color.FromRgb(0xC6, 0x28, 0x28),
        };
        box.Background = new SolidColorBrush(Color.FromArgb(0x30, c.R, c.G, c.B));
        if (dot is not null) dot.Fill = new SolidColorBrush(c);
    }

    private async void OnTestGo2rtc(object? sender, RoutedEventArgs e)
    {
        Go2rtcBox.IsVisible = true;
        Go2rtcBox.Background = Brushes.Transparent;
        Go2rtcText.Text = _t("Checking go2rtc...");
        var r = await _app.CheckGo2rtc();
        var (level, lines) = Labels.Go2rtc(r.State, r.Cameras.Count, r.Camera, r.Found, r.Method, r.Stream);
        Go2rtcText.Text = string.Join("\n", lines.Select(l => Texts.Fill(_t(l.Text), l.Values)));
        Paint(Go2rtcBox, null, level);
        Camera.ItemsSource = r.Cameras;
        await FillTestCameras();
    }

    private async Task FillTestCameras()
    {
        var cams = await _app.CameraNames();
        var keep = TestCamera.SelectedItem as string;
        TestCamera.ItemsSource = cams;
        Camera.ItemsSource = cams;
        var want = keep is not null && cams.Contains(keep) ? keep : Json.Str(_app.PlayerSettings(), "camera");
        TestCamera.SelectedItem = cams.Contains(want) ? want : cams.FirstOrDefault();
        TestAlert.IsEnabled = cams.Count > 0;
    }

    private void OnTestAlert(object? sender, RoutedEventArgs e)
        => _app.TestAlert(TestCamera.SelectedItem as string, Selected(TestPriority));

    private async void OnCopyDiagnostics(object? sender, RoutedEventArgs e)
    {
        HelpState.Text = _t("Collecting diagnostics...");
        var text = await _app.DiagnosticsText();
        if (Clipboard is { } cb) await cb.SetTextAsync(text);
        HelpState.Text = _t("Diagnostics copied");
    }

    /// <summary>Report a problem (#132): opens a pre-filled GitHub issue in the browser; the full report (without
    /// passwords or tokens) can be saved and pasted into it.</summary>
    private async void OnReport(object? sender, RoutedEventArgs e)
    {
        _report = await _app.ProblemReport();
        if (_report.Url.StartsWith("https://github.com/", StringComparison.Ordinal))
            Process.Start(new ProcessStartInfo(_report.Url) { UseShellExecute = true });
        HelpState.Text = _t("A GitHub issue opened in your browser with the player and the versions filled in. Save the report and paste it into the issue.");
    }

    private async void OnSaveReport(object? sender, RoutedEventArgs e)
    {
        try
        {
            _report ??= await _app.ProblemReport();
            var file = await StorageProvider.SaveFilePickerAsync(new FilePickerSaveOptions
            {
                SuggestedFileName = _report.FileName,
                DefaultExtension = "txt",
            });
            if (file is null) return;
            await using (var s = await file.OpenWriteAsync())
            await using (var w = new StreamWriter(s))
                await w.WriteAsync(_report.Text);
            HelpState.Text = _t("Report saved in %s").Replace("%s", file.Name);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            HelpState.Text = _t("Could not save the report: %s").Replace("%s", ex.Message);
        }
    }

    private void OnCloseClick(object? sender, RoutedEventArgs e) => Close();
}
