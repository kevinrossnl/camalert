// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
namespace CamAlert.Desktop.Core;

/// <summary>
/// Where the picture of a camera comes from: go2rtc itself in the local network (the desktop app plays RTSP, which
/// a browser cannot). The warm feed of <i>Keep cameras ready</i> or the <c>&lt;camera&gt;_jpeg</c> helper is used for
/// MJPEG when there is one, as on the other players.
/// </summary>
/// <param name="Base">go2rtc's HTTP address (http://192.168.1.10:1984)</param>
/// <param name="Stream">the camera's stream name on that server</param>
/// <param name="RtspPort">go2rtc's RTSP port (setting rtsp_port, usually 8554)</param>
/// <param name="MjpegStream">the stream for MJPEG (warm feed or helper), "" = the camera itself</param>
/// <param name="Query">extra query for go2rtc (none today)</param>
public sealed record PictureSources(string Base, string Stream, int RtspPort, string MjpegStream, string Query)
{
    public bool IsSet => Base.Length > 0 && Stream.Length > 0;

    private string Host => Uri.TryCreate(Base, UriKind.Absolute, out var u) ? u.Host : "";

    private static string Q(string s) => Uri.EscapeDataString(s);

    /// <summary>rtsp://host:8554/stream: go2rtc restreams every camera over RTSP.</summary>
    public string Rtsp => $"rtsp://{(Host.Contains(':') ? "[" + Host + "]" : Host)}:{RtspPort}/{Q(Stream)}";

    public string Mjpeg => $"{Base.TrimEnd('/')}/api/stream.mjpeg?src={Q(MjpegStream.Length > 0 ? MjpegStream : Stream)}";

    public string Frame => $"{Base.TrimEnd('/')}/api/frame.jpeg?src={Q(Stream)}";

    /// <summary>go2rtc's cached frame: at once, at most 10 s old (#110).</summary>
    public string Cached => $"{Base.TrimEnd('/')}/api/frame.jpeg?src={Q(Stream)}&cache=10s";
}
