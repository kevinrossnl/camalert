// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.IO.Pipes;

namespace CamAlert.Desktop;

/// <summary>One CamAlert per user: a second start asks the running one to open its settings and ends.</summary>
internal sealed class SingleInstance : IDisposable
{
    private static readonly string Name = "CamAlert-" + Environment.UserName;
    private readonly Mutex _mutex;
    private readonly CancellationTokenSource _stop = new();

    private SingleInstance(Mutex m) => _mutex = m;

    /// <summary>The running app asks to show its settings.</summary>
    public static event Action? Activated;

    public static SingleInstance? Acquire(string[] args)
    {
        var m = new Mutex(true, Name, out var created);
        if (!created)
        {
            m.Dispose();
            try
            {
                using var c = new NamedPipeClientStream(".", Name, PipeDirection.Out);
                c.Connect(2000);
                c.WriteByte(1);
            }
            catch (Exception e) when (e is IOException or TimeoutException)
            {
            }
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
                if (server.ReadByte() == 1) Activated?.Invoke();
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
