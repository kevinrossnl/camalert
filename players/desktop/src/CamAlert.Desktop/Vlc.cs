// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using LibVLCSharp.Shared;

namespace CamAlert.Desktop;

/// <summary>The one LibVLC of the app (camera pictures and the chime). Created on first use.</summary>
internal static class Vlc
{
    private static LibVLC? _vlc;
    private static string? _error;

    /// <summary>LibVLC, or null when it cannot be loaded (Linux without libvlc): the app then uses MJPEG/frames.</summary>
    public static LibVLC? Instance
    {
        get
        {
            if (_vlc is not null || _error is not null) return _vlc;
            try
            {
                LibVLCSharp.Shared.Core.Initialize();
                _vlc = new LibVLC("--no-video-title-show", "--no-snapshot-preview", "--no-osd", "--quiet");
            }
            catch (Exception e)
            {
                _error = e.Message;
                App.Log("LibVLC not available: " + e.Message);
            }
            return _vlc;
        }
    }

    public static string Version => Instance?.Version ?? "-";

    public static string? Error => _error;

    /// <summary>Plays the chime (the same sound as on the TV players).</summary>
    public static void Chime(string wavPath)
    {
        var vlc = Instance;
        if (vlc is null || !File.Exists(wavPath)) return;
        var media = new Media(vlc, new Uri(wavPath));
        var mp = new MediaPlayer(media);
        mp.EndReached += (_, _) => ThreadPool.QueueUserWorkItem(_ =>
        {
            mp.Dispose();
            media.Dispose();
        });
        mp.Play();
    }
}
