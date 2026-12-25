namespace Sts2CoopPlayer;

// Pure control state, independent of Godot. All calls are serialized on the game thread.
internal sealed class DecisionGuard
{
    private readonly OperationGate _operations;
    public DecisionGuard(int minimumIntervalMilliseconds = OperationGate.DefaultIntervalMilliseconds)
        => _operations = new(minimumIntervalMilliseconds);
    private string? _fingerprint;
    private object? _runIdentity;
    private object? _combatIdentity;
    private long _changedAt;
    private long _armedUntil;
    private int _remaining;
    private readonly HashSet<string> _consumed = new(StringComparer.Ordinal);
    public string Session { get; private set; } = Guid.NewGuid().ToString("N");
    public string Combat { get; private set; } = Guid.NewGuid().ToString("N");
    public long Revision { get; private set; }
    public bool Busy { get; private set; }
    public bool Ready { get; private set; }

    public TimingSnapshot Timing(long now) => _operations.Snapshot(now);
    public void ConfigureInterval(int milliseconds, long now) => _operations.Configure(milliseconds, now);

    public void Observe(object? run, object? combat, string fingerprint, bool actionable, long now)
    {
        if (!ReferenceEquals(run, _runIdentity))
        {
            _runIdentity = run;
            Session = Guid.NewGuid().ToString("N");
            _fingerprint = null;
            Disarm();
            _consumed.Clear();
        }
        if (!ReferenceEquals(combat, _combatIdentity))
        {
            _combatIdentity = combat;
            Combat = Guid.NewGuid().ToString("N");
            _fingerprint = null;
        }
        if (_fingerprint != fingerprint)
        {
            _fingerprint = fingerprint;
            _changedAt = now;
            Revision++;
        }
        Ready = actionable && !Busy && now - _changedAt >= 200;
    }

    public void Arm(string session, long revision, int steps, long now)
    {
        if (session != Session || revision != Revision || !Ready || Busy)
            throw new InvalidOperationException("stale_or_not_ready");
        if (steps is < 1 or > 1000) throw new InvalidOperationException("invalid_step_budget");
        _remaining = steps;
        _armedUntil = now + 30_000;
    }

    public bool Armed(long now) => _remaining > 0 && now <= _armedUntil;

    public void Begin(string session, long revision, string requestId, long now)
    {
        if (Busy) throw new OperationGateException("action_in_flight");
        if (string.IsNullOrWhiteSpace(requestId) || requestId.Length > 128)
            throw new InvalidOperationException("invalid_request_id");
        if (_consumed.Contains(requestId)) throw new InvalidOperationException("duplicate_request");
        if (!Armed(now)) throw new InvalidOperationException("not_armed_or_lease_expired");
        if (session != Session || revision != Revision || !Ready || Busy)
            throw new InvalidOperationException("stale_or_not_ready");
        Admit(requestId, now);
        _remaining--;
        _armedUntil = now + 30_000;
    }

    // A consumed, turn-bound native offer is the explicit authorization for one batch.
    public void BeginSequence(string requestId, long now)
    {
        if (Busy) throw new OperationGateException("action_in_flight");
        if (string.IsNullOrWhiteSpace(requestId) || requestId.Length > 128)
            throw new InvalidOperationException("invalid_request_id");
        if (_consumed.Contains(requestId)) throw new InvalidOperationException("duplicate_request");
        Admit(requestId, now);
        _remaining = 0;
    }

    private void Admit(string requestId, long now)
    {
        _operations.Begin(now); // No request consumption or budget loss on cooldown rejection.
        _consumed.Add(requestId);
        Busy = true;
        Ready = false;
        Revision++; // One snapshot can never be used twice, even for identical-looking actions.
    }

    public void Finish(bool succeeded)
    {
        _operations.Finish();
        Busy = false;
        Ready = false;
        _fingerprint = null;
        if (!succeeded) Disarm();
    }

    public void Disarm()
    {
        _remaining = 0;
        _armedUntil = 0;
        _fingerprint = null;
        Ready = false;
    }
}
