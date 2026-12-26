// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.IO.Pipes;
using CamAlert.Desktop.Core;

namespace CamAlert.Desktop;

/// <summary>One CamAlert per user: a second start asks the running one to open its settings and ends. When it is another
/// version (a newer zip in another folder), the running one ends and the new one takes over (#170).</summary>
internal sealed class SingleInstance : IDisposable
{
    private static readonly string Name = "CamAlert-" + Environment.UserName;
    private readonly Mutex _mutex;
    private readonly CancellationTokenSource _stop = new();

    private SingleInstance(Mutex m) => _mutex = m;

    /// <summary>The running app asks to show its settings.</summary>
    public static event Action? Activated;

    /// <summary>Another version was started: end, it takes over.</summary>
    public static event Action? Replaced;

    public static SingleInstance? Acquire(string[] args)
    {
        if (TryOwn() is { } first) return first;
        var autostart = AppArgs.Parse(args).Autostart;
        try
        {
            using var c = new NamedPipeClientStream(".", Name, PipeDirection.Out);
            c.Connect(2000);
            c.Write(SecondStart.Message(CoreData.Instance.Version, autostart));
        }
        catch (Exception e) when (e is IOException or TimeoutException)
        {
        }
        // another version ends now; the same one stays
        for (var i = 0; i < 15 && !autostart; i++)
        {
            Thread.Sleep(200);
            if (TryOwn() is { } next) return next;
        }
        return null;
    }

    private static SingleInstance? TryOwn()
    {
        var m = new Mutex(true, Name, out var created);
        if (!created)
        {
            m.Dispose();
            return null;
        }
        var s = new SingleInstance(m);
        _ = s.Listen();
        return s;
    }

    private async Task Listen()
    {
        while (!_stop.IsCancellationRequested)
        {
            try
            {
                await using var server = new NamedPipeServerStream(Name, PipeDirection.In, 1, PipeTransmissionMode.Byte,
                                                                    PipeOptions.Asynchronous);
                await server.WaitForConnectionAsync(_stop.Token);
                using var message = new MemoryStream();
                await server.CopyToAsync(message, _stop.Token);
                var over = SecondStart.TakesOver(message.ToArray(), CoreData.Instance.Version);
                if (over == true) Replaced?.Invoke();
                else if (over == false) Activated?.Invoke();
            }
            catch (OperationCanceledException)
            {
                return;
            }
            catch (IOException)
            {
                await Task.Delay(500);
            }
        }
    }

    public void Dispose()
    {
        _stop.Cancel();
        _mutex.ReleaseMutex();
        _mutex.Dispose();
    }
}
