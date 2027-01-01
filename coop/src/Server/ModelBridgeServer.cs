using System.Net;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using MegaCrit.Sts2.Core.Logging;
using STS2AIAgent.Game;
using STS2AIAgent.Server;

namespace Sts2CoopPlayer;

internal sealed class ModelBridgeServer : IDisposable
{
    internal const string Protocol = "sts2-coop-player-v1";
    private readonly HttpListener _listener = new();
    private readonly DecisionGuard _guard = new(ReadInitialInterval());
    private readonly string _token = Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
    private readonly CancellationTokenSource _stop = new();
    private readonly SemaphoreSlim _requests = new(8);
    private string? _discovery;
    private BridgeFrame? _lastFrame;
    private NativeSequence? _offer;
    private HandReceipt? _receipt;
    private static readonly JsonSerializerOptions Json = new() { PropertyNameCaseInsensitive = false };

    public void Start()
    {
        var port = int.TryParse(Environment.GetEnvironmentVariable("STS2_COOP_PORT"), out var configured) ? configured : 18376;
        if (port is < 1024 or > 65535) throw new InvalidOperationException("Invalid bridge port");
        var url = $"http://127.0.0.1:{port}/";
        _listener.Prefixes.Add(url);
        _listener.Start();
        var dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Sts2CoopPlayer");
        Directory.CreateDirectory(dir);
        _discovery = Path.Combine(dir, $"connection-{Environment.ProcessId}.json");
        File.WriteAllText(_discovery, JsonSerializer.Serialize(new {
            protocol = Protocol, url, token = _token, pid = Environment.ProcessId,
            started_utc = DateTimeOffset.UtcNow,
        }));
        _ = Task.Run(Listen);
        Log.Info($"[Sts2CoopPlayer] Loopback discovery: {_discovery} (contains a local credential; do not share)");
    }

    private async Task Listen()
    {
        while (!_stop.IsCancellationRequested)
        {
            try
            {
                var context = await _listener.GetContextAsync();
                if (!await _requests.WaitAsync(0))
                {
                    context.Response.StatusCode = 429;
                    context.Response.Close();
                    continue;
                }
                _ = Handle(context).ContinueWith(_ => _requests.Release(), TaskScheduler.Default);
            }
            catch (Exception) when (_stop.IsCancellationRequested) { break; }
            catch (Exception ex) { Log.Error($"[Sts2CoopPlayer] Listener failed: {ex.GetType().Name}"); break; }
        }
    }

    private object Capture(bool sequence = false)
    {
        var frame = GameStateService.BuildBridgeFrame();
        _lastFrame = frame;
        var retained = _receipt?.Resolve(frame.CombatIdentity, frame.LocalHand,
            frame.LivingTargets, Environment.TickCount64);
        if (retained == null && frame.reason != "waiting_for_action_queue") _receipt = null;
        // Include public object identities in the *internal* guard hash, not the actor payload.
        var encoded = JsonSerializer.Serialize(frame, Json) + string.Join(",", frame.Identities.Select(RuntimeHelpers.GetHashCode));
        var fingerprint = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(encoded)));
        _guard.Observe(frame.RunIdentity, frame.CombatIdentity, fingerprint, frame.options.Count > 0, Environment.TickCount64);
        var timing = _guard.Timing(Environment.TickCount64);
        if (sequence)
            _offer = !_guard.Busy && timing.remaining_wait_ms == 0 ? NativeSequence.Offer(frame) : null;
        return new {
            protocol = Protocol,
            control = new {
                session = _guard.Session, combat = _guard.Combat, revision = _guard.Revision,
                quicksl_auto = QuickSlConsent.Enabled,
                sequence = sequence ? _offer?.Id : null,
                guarded_flow = true, retained,
                ready = _guard.Ready, busy = _guard.Busy, armed = _guard.Armed(Environment.TickCount64),
                can_execute = _guard.Ready && _guard.Armed(Environment.TickCount64) && timing.remaining_wait_ms == 0,
            },
            operation_timing = timing,
            frame,
        };
    }

    private async Task Handle(HttpListenerContext context)
    {
        var actionAdmitted = 0;
        try
        {
            if (context.Request.RemoteEndPoint == null || !IPAddress.IsLoopback(context.Request.RemoteEndPoint.Address)
                || context.Request.Headers["Origin"] != null || !Authorized(context.Request))
                throw new ApiException(403, "forbidden", "Loopback bearer authentication required; browser origins are denied.");
            var path = context.Request.Url?.AbsolutePath;
            object response;
            if (context.Request.HttpMethod == "GET" && path == "/health")
                response = new { protocol = Protocol, mode = "public_observation_native_actions", source = "AGPL-3.0; source accompanies package" };
            else if (context.Request.HttpMethod == "GET" && path == "/observation")
                response = await GameThread.InvokeAsync(() => Capture(context.Request.QueryString["sequence"] == "1"))
                    .WaitAsync(TimeSpan.FromSeconds(5));
            else if (context.Request.HttpMethod == "GET" && path == "/configuration")
                response = await GameThread.InvokeAsync(Configuration).WaitAsync(TimeSpan.FromSeconds(5));
            else if (context.Request.HttpMethod == "POST" && path is "/arm" or "/disarm" or "/action" or "/configuration" or "/quicksl" or "/sequence")
            {
                var body = await ReadRequest(context.Request);
                // A timed-out queued request must not execute later when the game resumes.
                var deadline = Environment.TickCount64 + 5000;
                response = await GameThread.InvokeAsync(async () => {
                    if (Environment.TickCount64 > deadline) throw new ApiException(408, "expired_request", "Request expired before game-thread dispatch.");
                    if (path == "/disarm") { _offer = null; _receipt = null; _guard.Disarm(); QuickSlConsent.Disable(); return (object)new { status = "disarmed" }; }
                    if (path == "/sequence")
                    {
                        if (_offer == null || body.offer != _offer.Id || body.plays == null)
                            throw new InvalidOperationException("unknown_or_consumed_offer");
                        _receipt = null;
                        var active = _offer;
                        _offer = null;
                        active.Validate(body.plays, body.spend_tag);
                        _guard.BeginSequence(body.request_id, Environment.TickCount64);
                        Interlocked.Exchange(ref actionAdmitted, 1);
                        bool submitted = false;
                        try
                        {
                            var result = active.Enqueue(body.plays, body.request_id);
                            submitted = true;
                            return result;
                        }
                        finally { _guard.Finish(submitted); }
                    }
                    if (path == "/quicksl")
                    {
                        if (body.check)
                        {
                            QuickSlConsent.Prepare();
                            return (object)new { quicksl_hooks = true, quicksl_auto = QuickSlConsent.Enabled };
                        }
                        if (body.approve == true)
                        {
                            Capture();
                            if (body.session != _guard.Session || body.revision != _guard.Revision || _guard.Busy)
                                throw new InvalidOperationException("stale_or_busy");
                            QuickSlConsent.Enable();
                        }
                        else QuickSlConsent.Disable();
                        return (object)new { quicksl_auto = QuickSlConsent.Enabled };
                    }
                    if (path == "/configuration")
                    {
                        if (body.min_operation_interval_ms is not { } interval)
                            throw new ApiException(400, "invalid_operation_interval", "min_operation_interval_ms is required.");
                        _guard.ConfigureInterval(interval, Environment.TickCount64);
                        return Configuration();
                    }
                    Capture(); // Revalidate on the SAME thread immediately before native dispatch.
                    if (path == "/arm")
                    {
                        if (body.steps != 1) throw new InvalidOperationException("single_step_only");
                        _guard.Arm(body.session, body.revision, body.steps, Environment.TickCount64);
                        return (object)new { status = "armed", steps = body.steps, lease_seconds = 30 };
                    }
                    var frame = _lastFrame!;
                    var option = frame.options.SingleOrDefault(o => o.id == body.option_id)
                        ?? throw new ApiException(409, "illegal_option", "Option not present in the current decision.");
                    if (option.spends_tag_team && !body.spend_tag)
                        throw new ApiException(409, "tag_team_reserved", "Explicit confirmation required for this attack.");
                    _guard.Begin(body.session, body.revision, body.request_id, Environment.TickCount64);
                    _receipt = null;
                    _offer = null;
                    Interlocked.Exchange(ref actionAdmitted, 1);
                    var succeeded = false;
                    try
                    {
                        if (option.MenuAction is { } click)
                        {
                            click();
                            succeeded = true;
                            return (object)new { status = "pending", request_id = body.request_id, executed = true };
                        }
                        var result = await GameActionService.ExecuteAsync(option.Native);
                        succeeded = result.status is "completed" or "pending";
                        if (result.status == "completed" && option.Native.action == "play_card" &&
                            option.Native.card_index is int index && frame.CombatIdentity != null &&
                            frame.LocalHand != null && frame.LivingTargets != null)
                            _receipt = new HandReceipt(body.request_id, frame.CombatIdentity,
                                frame.LocalHand, frame.LivingTargets, index, Environment.TickCount64);
                        if (succeeded && option.Native.action == "close_shop_inventory")
                            GameStateService.BridgeShopExitRoom = MegaCrit.Sts2.Core.Runs.RunManager.Instance.DebugOnlyGetState()?.CurrentRoom;
                        // Do NOT return the upstream response's raw state or agent_view.
                        return (object)new { status = result.status, request_id = body.request_id, executed = succeeded };
                    }
                    finally { _guard.Finish(succeeded); }
                }).WaitAsync(TimeSpan.FromSeconds(25));
            }
            else throw new ApiException(404, "not_found", "Endpoint not supported.");
            await Reply(context, 200, response);
        }
        catch (Exception ex)
        {
            try
            {
                // Fail closed. No retries or fallback policy after uncertain action completion.
                // Cooldown/busy admission failures did not execute and must not consume
                // the arm budget or cancel the unrelated action that is already in flight.
                if (Volatile.Read(ref actionAdmitted) == 1)
                    _ = GameThread.InvokeAsync(() => { _guard.Disarm(); return true; });
                var code = ex is ApiException api ? api.Code : ex is OperationGateException ? ex.Message
                    : ex is TimeoutException ? "game_thread_timeout" : ex is JsonException ? "invalid_json" : "request_rejected";
                var status = ex is ApiException a ? a.StatusCode : ex is OperationGateException gate
                    ? gate.Message == "operation_interval" ? 429 : gate.Message == "invalid_operation_interval" ? 400 : 409
                    : ex is TimeoutException ? 504 : ex is JsonException ? 400 : 409;
                var wait = (ex as OperationGateException)?.RemainingMilliseconds;
                if (wait > 0) context.Response.Headers["Retry-After"] = ((wait.Value + 999) / 1000).ToString();
                await Reply(context, status, new { error = code, message = ex is InvalidOperationException ? ex.Message : code,
                    executed = ex is OperationGateException ? (bool?)false : null,
                    remaining_wait_ms = wait });
            }
            catch { /* Disconnected client; never replay an action. */ }
        }
        finally { context.Response.Close(); }
    }

    private object Configuration() => new {
        protocol = Protocol,
        operation_timing = _guard.Timing(Environment.TickCount64),
        minimum_allowed_ms = 0, maximum_allowed_ms = OperationGate.MaximumIntervalMilliseconds,
        clock = "monotonic", semantics = "start_to_start_no_queue",
    };

    private static int ReadInitialInterval()
    {
        var value = Environment.GetEnvironmentVariable("STS2_COOP_MIN_INTERVAL_MS");
        if (value == null) return OperationGate.DefaultIntervalMilliseconds;
        if (!int.TryParse(value, out var interval) || interval is < 0 or > OperationGate.MaximumIntervalMilliseconds)
            throw new InvalidOperationException("STS2_COOP_MIN_INTERVAL_MS must be an integer in 0..60000.");
        return interval;
    }

    private bool Authorized(HttpListenerRequest request)
    {
        var expected = Encoding.UTF8.GetBytes("Bearer " + _token);
        var actual = Encoding.UTF8.GetBytes(request.Headers["Authorization"] ?? "");
        return CryptographicOperations.FixedTimeEquals(expected, actual);
    }

    private static async Task<ControlRequest> ReadRequest(HttpListenerRequest request)
    {
        if (request.ContentLength64 is < 0 or > 4096)
            throw new ApiException(413, "request_too_large", "A bounded request body is required.");
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(3));
        return await JsonSerializer.DeserializeAsync<ControlRequest>(request.InputStream, Json, timeout.Token)
            ?? throw new ApiException(400, "invalid_request", "JSON body required.");
    }

    private static async Task Reply(HttpListenerContext context, int status, object value)
    {
        var bytes = JsonSerializer.SerializeToUtf8Bytes(value, Json);
        context.Response.StatusCode = status;
        context.Response.ContentType = "application/json; charset=utf-8";
        context.Response.Headers["Cache-Control"] = "no-store";
        context.Response.ContentLength64 = bytes.Length;
        await context.Response.OutputStream.WriteAsync(bytes);
    }

    public void Dispose()
    {
        _stop.Cancel();
        _listener.Close();
        if (_discovery != null && File.Exists(_discovery)) File.Delete(_discovery);
    }

    private sealed class ControlRequest
    {
        public string session { get; init; } = "";
        public long revision { get; init; }
        public int steps { get; init; } = 1;
        public bool spend_tag { get; init; }
        public bool? approve { get; init; }
        public bool check { get; init; }
        public string? offer { get; init; }
        public string[]? plays { get; init; }
        public string option_id { get; init; } = "";
        public string request_id { get; init; } = "";
        public int? min_operation_interval_ms { get; init; }
    }
}
