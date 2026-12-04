// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using CamAlert.Desktop.Core;
using LibVLCSharp.Avalonia;
using LibVLCSharp.Shared;

namespace CamAlert.Desktop;

/// <summary>
/// One camera in an alert window. The picture comes in this order: go2rtc's cached frame at once (#110); then the
/// camera over RTSP with LibVLC (full resolution and frame rate, hardware decoding); when that brings no video in
/// time, the MJPEG of its warm feed / &lt;camera&gt;_jpeg helper or the camera itself (LibVLC); and when that fails
/// too, single frames about once a second (a camera on single frames stays on them for the session, #138).
/// </summary>
public sealed class CameraTile : Panel
{
    private const int RtspTimeoutMs = 6000;
    private const int MjpegTimeoutMs = 5000;
    private readonly PictureSources _src;
    private readonly Func<string, string> _t;
    private readonly HttpClient _http;
    private readonly bool _sound;
    private readonly bool _photo;
    private readonly ISet<string> _streamless;
    private readonly CancellationTokenSource _stop = new();
    private readonly Image _still = new() { Stretch = Stretch.Uniform };
    // the native video surface covers everything under it: 1x1 until LibVLC shows video, so the first frame stays visible
    private readonly VideoView _video = new() { IsVisible = false };
    private readonly Border _messageBox;
    private readonly TextBlock _message;
    private MediaPlayer? _player;
    private Media? _media;
    private string _error = "";
    private readonly List<string> _fallbacks = [];
    private int _frames;

    /// <param name="photo">a notification: the cached frame only</param>
    /// <param name="streamless">cameras whose MJPEG brought nothing this session (shared by every window)</param>
    public CameraTile(PictureSources src, string? name, Func<string, string> t, HttpClient http, bool sound, bool photo,
                      ISet<string> streamless)
    {
        _src = src;
        _t = t;
        _http = http;
        _sound = sound;
        _photo = photo;
        _streamless = streamless;
        Background = Brushes.Black;
        _message = new TextBlock
        {
            Foreground = Brushes.White, FontSize = 18, TextWrapping = TextWrapping.Wrap, TextAlignment = TextAlignment.Center,
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new(12),
            Text = t("Loading picture..."),
        };
        _messageBox = new Border { Background = new SolidColorBrush(Color.FromArgb(0x8C, 0, 0, 0)), Child = _message };
        Children.Add(_still);
        Children.Add(_video);
        Children.Add(_messageBox);
        if (name is not null)
        {
            Children.Add(new Border
            {
                Background = new SolidColorBrush(Color.FromArgb(0x8C, 0, 0, 0)), VerticalAlignment = VerticalAlignment.Bottom,
                Padding = new(8, 3), Child = new TextBlock { Text = name, Foreground = Brushes.White },
            });
        }
    }

    public string Method { get; private set; } = "-";

    public string Camera => _src.Stream;

    public async Task Start()
    {
        if (!_src.IsSet)
        {
            Say("go2rtc address not set");
            return;
        }
        await FirstFrame();
        if (_photo || _stop.IsCancellationRequested) return;
        if (Vlc.Instance is { } vlc)
        {
            if (await TryPlay(vlc, _src.Rtsp, "rtsp", RtspTimeoutMs)) return;
            if (_stop.IsCancellationRequested) return;
            if (!_streamless.Contains(_src.Stream) && await TryPlay(vlc, _src.Mjpeg, "mjpeg", MjpegTimeoutMs)) return;
            if (_stop.IsCancellationRequested) return;
            _streamless.Add(_src.Stream);
        }
        await Frames();
    }

    private async Task FirstFrame()
    {
        var bmp = await Fetch(_src.Cached);
        if (bmp is not null && !_video.IsVisible)
        {
            ShowStill(bmp);
            Method = _photo ? _t("single frames") : Method;
        }
        else if (bmp is null && _photo) Say("Camera not reachable");
    }

    private async Task<bool> TryPlay(LibVLC vlc, string url, string method, int timeoutMs)
    {
        StopPlayer();
        var playing = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        _media = new Media(vlc, new Uri(url));
        _media.AddOption(":network-caching=300");
        if (method == "rtsp") _media.AddOption(":rtsp-tcp");
        if (!_sound) _media.AddOption(":no-audio");
        _player = new MediaPlayer(_media) { EnableHardwareDecoding = true, EnableKeyInput = false, EnableMouseInput = false };
        _player.Vout += (_, e) => { if (e.Count > 0) playing.TrySetResult(true); };
        _player.EncounteredError += (_, _) => playing.TrySetResult(false);
        _player.EndReached += (_, _) => playing.TrySetResult(false);
        _video.MediaPlayer = _player;
        Shrink(true);
        _video.IsVisible = true;
        _player.Play();
        bool ok;
        try
        {
            ok = await playing.Task.WaitAsync(TimeSpan.FromMilliseconds(timeoutMs), _stop.Token);
        }
        catch (Exception e) when (e is TimeoutException or OperationCanceledException)
        {
            ok = false;
            _error = method + ": no video in time";
        }
        if (ok)
        {
            Shrink(false);
            Method = method == "rtsp" ? "RTSP (LibVLC)" : "MJPEG (LibVLC)";
            _messageBox.IsVisible = false;
            _still.IsVisible = false;
            return true;
        }
        if (_error.Length == 0 || !_error.StartsWith(method)) _error = method + ": error";
        _fallbacks.Add(method);
        _video.IsVisible = false;
        StopPlayer();
        return false;
    }

    private void Shrink(bool on)
    {
        _video.Width = on ? 1 : double.NaN;
        _video.Height = on ? 1 : double.NaN;
        _video.HorizontalAlignment = on ? HorizontalAlignment.Left : HorizontalAlignment.Stretch;
        _video.VerticalAlignment = on ? VerticalAlignment.Top : VerticalAlignment.Stretch;
    }

    private async Task Frames()
    {
        Method = _t("single frames");
        while (!_stop.IsCancellationRequested)
        {
            var bmp = await Fetch(_src.Frame);
            if (bmp is not null)
            {
                ShowStill(bmp);
                _frames++;
            }
            else if (_frames == 0 && _still.Source is null) Say("Camera not reachable");
            try
            {
                await Task.Delay(1000, _stop.Token);
            }
            catch (TaskCanceledException)
            {
                return;
            }
        }
    }

    private async Task<Bitmap?> Fetch(string url)
    {
        try
        {
            using var r = await _http.GetAsync(url, _stop.Token);
            if (!r.IsSuccessStatusCode) return null;
            var bytes = await r.Content.ReadAsByteArrayAsync(_stop.Token);
            if (!MjpegReader.CompleteJpeg(bytes)) return null; // a whole JPEG only
            return new Bitmap(new MemoryStream(bytes));
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or ArgumentException or InvalidOperationException)
        {
            if (e is not TaskCanceledException) _error = e.Message;
            return null;
        }
    }

    private void ShowStill(Bitmap bmp)
    {
        var old = _still.Source as Bitmap;
        _still.Source = bmp;
        _still.IsVisible = true;
        _messageBox.IsVisible = false;
        old?.Dispose();
    }

    private void Say(string msgid)
    {
        _message.Text = _t(msgid);
        _messageBox.IsVisible = true;
    }

    /// <summary>The diagnostics of this camera (#139): no token or address, only the stream name.</summary>
    public string Diagnostics()
    {
        uint w = 0, h = 0;
        var size = _player is { } p && p.Size(0, ref w, ref h) && w > 0 ? $"{w}x{h}" : _still.Source is Bitmap b ? $"{b.PixelSize.Width}x{b.PixelSize.Height}" : "-";
        var fps = _player?.Fps is float f && f > 0 ? f.ToString("0.0") : "-";
        return $"[{_src.Stream}] {_t("Picture")}: {Method}  {_t("Resolution")}: {size}  {_t("Frame rate")}: {fps}  "
            + $"{_t("Fallbacks")}: {(_fallbacks.Count > 0 ? string.Join(", ", _fallbacks) : "-")}  "
            + $"{_t("Last error")}: {(_error.Length > 0 ? Report.Scrub(_error) : "-")}";
    }

    public void Stop()
    {
        _stop.Cancel();
        StopPlayer();
    }

    private void StopPlayer()
    {
        var p = _player;
        var m = _media;
        _player = null;
        _media = null;
        if (p is null) return;
        _video.MediaPlayer = null;
        ThreadPool.QueueUserWorkItem(_ => // Stop() blocks: never on the UI thread
        {
            p.Stop();
            p.Dispose();
            m?.Dispose();
        });
    }
}
