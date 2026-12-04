// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
namespace CamAlert.Desktop.Core;

/// <summary>Time and timers (a fake one in the tests).</summary>
public interface IClock
{
    double Now { get; }

    IDisposable After(TimeSpan delay, Action action);
}

/// <summary>Real time; the timer calls back on the thread pool (the app marshals to its UI thread).</summary>
public sealed class SystemClock : IClock
{
    public double Now => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0;

    public IDisposable After(TimeSpan delay, Action action)
        => new Timer(_ => action(), null, delay, Timeout.InfiniteTimeSpan);
}
