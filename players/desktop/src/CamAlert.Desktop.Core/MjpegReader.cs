// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
namespace CamAlert.Desktop.Core;

/// <summary>
/// Complete JPEG frames from an MJPEG stream (multipart/x-mixed-replace), found by their start (FF D8) and end
/// (FF D9) markers: only whole pictures are ever drawn (#138).
/// </summary>
public sealed class MjpegReader(Stream stream, int maxFrame = 8 * 1024 * 1024)
{
    private readonly byte[] _buf = new byte[65536];
    private readonly MemoryStream _pending = new();

    public static bool CompleteJpeg(byte[] b)
        => b.Length > 4 && b[0] == 0xFF && b[1] == 0xD8 && b[^2] == 0xFF && b[^1] == 0xD9;

    /// <summary>The next complete frame, or null at the end of the stream.</summary>
    public async Task<byte[]?> Next(CancellationToken ct)
    {
        while (true)
        {
            if (Extract() is { } frame) return frame;
            var n = await stream.ReadAsync(_buf, ct).ConfigureAwait(false);
            if (n <= 0) return null;
            _pending.Write(_buf, 0, n);
            if (_pending.Length > maxFrame) throw new IOException("MJPEG frame too large");
        }
    }

    private byte[]? Extract()
    {
        var data = _pending.GetBuffer();
        var len = (int)_pending.Length;
        var start = Find(data, len, 0xD8, 0);
        if (start < 0)
        {
            Keep(data, len, Math.Max(0, len - 1));
            return null;
        }
        var end = Find(data, len, 0xD9, start + 2);
        if (end < 0)
        {
            Keep(data, len, start);
            return null;
        }
        var frame = data.AsSpan(start, end + 2 - start).ToArray();
        Keep(data, len, end + 2);
        return frame;
    }

    private static int Find(byte[] d, int len, byte marker, int from)
    {
        for (var i = from; i < len - 1; i++)
        {
            if (d[i] == 0xFF && d[i + 1] == marker) return i;
        }
        return -1;
    }

    private void Keep(byte[] data, int len, int from)
    {
        var rest = data.AsSpan(from, len - from).ToArray();
        _pending.SetLength(0);
        _pending.Write(rest);
    }
}
