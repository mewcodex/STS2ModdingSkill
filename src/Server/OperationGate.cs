namespace Sts2ModelPlayer;

internal sealed class OperationGateException(string code, long remainingMilliseconds = 0)
    : InvalidOperationException(code)
{
    public long RemainingMilliseconds { get; } = remainingMilliseconds;
}

// One process-wide gate for ALL native mutations, regardless of option/screen/client.
// Times are monotonic milliseconds, never wall time. The caller supplies TickCount64.
internal sealed class OperationGate
{
    public const int DefaultIntervalMilliseconds = 500;
    public const int MaximumIntervalMilliseconds = 60_000;
    private readonly object _sync = new();
    private int _interval;
    private bool _busy;
    private long? _lastStart;
    private int _committedInterval;
    private long _lastClock = long.MinValue;

    public OperationGate(int interval = DefaultIntervalMilliseconds)
    {
        ValidateInterval(interval);
        _interval = interval;
    }

    public TimingSnapshot Snapshot(long now)
    {
        lock (_sync)
        {
            CheckClock(now);
            return new(_interval, Remaining(now), _busy);
        }
    }

    public void Configure(int interval, long now)
    {
        ValidateInterval(interval);
        lock (_sync)
        {
            CheckClock(now);
            if (_busy) throw new OperationGateException("action_in_flight");
            _interval = interval;
            // A reduction cannot erase the interval committed by the previous action.
            // An increase immediately extends any still-applicable cooldown.
            if (_lastStart.HasValue) _committedInterval = Math.Max(_committedInterval, interval);
        }
    }

    public void Begin(long now)
    {
        lock (_sync)
        {
            CheckClock(now);
            if (_busy) throw new OperationGateException("action_in_flight");
            var remaining = Remaining(now);
            if (remaining > 0) throw new OperationGateException("operation_interval", remaining);
            _busy = true;
            _lastStart = now;
            _committedInterval = _interval;
        }
    }

    public void Finish()
    {
        lock (_sync) _busy = false;
        // Failure, disarm, a new run, and a new client never clear the previous start.
    }

    private long Remaining(long now) => _lastStart is { } start
        ? Math.Max(0, _committedInterval - (now - start)) : 0;

    private void CheckClock(long now)
    {
        if (now < _lastClock) throw new OperationGateException("non_monotonic_clock");
        _lastClock = now;
    }

    private static void ValidateInterval(int interval)
    {
        if (interval is < 0 or > MaximumIntervalMilliseconds)
            throw new OperationGateException("invalid_operation_interval");
    }
}

internal sealed record TimingSnapshot(int min_operation_interval_ms, long remaining_wait_ms, bool in_flight);
