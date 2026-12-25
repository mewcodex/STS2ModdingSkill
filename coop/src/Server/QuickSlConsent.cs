using System.Reflection;
using HarmonyLib;
using MegaCrit.Sts2.Core.Logging;
using MegaCrit.Sts2.Core.Multiplayer.Game;
using MegaCrit.Sts2.Core.Runs;
using STS2AIAgent.Game;

namespace Sts2CoopPlayer;

// Only intercept QuickSL's own vote dialogs, after QuickSL has validated the sender.
// No synthetic messages and no automation of generic confirmation dialogs.
internal static class QuickSlConsent
{
    private const string PatchId = "Sts2CoopPlayer.QuickSlConsent";
    private static bool installed;
    private static object? service;
    private static ulong[] seats = [];
    internal static bool Enabled => service != null && ReferenceEquals(service, RunManager.Instance.NetService)
        && GameStateService.CoopActive() && RunManager.Instance.DebugOnlyGetState() is { } run
        && seats.SequenceEqual(run.Players.Select(p => p.NetId).Order());

    public static void Disable() { service = null; seats = []; }

    public static void Prepare()
    {
        if (!installed) Install();
    }

    public static void Enable()
    {
        Disable();
        var run = RunManager.Instance.DebugOnlyGetState();
        if (run == null || !GameStateService.CoopActive() || run.Players.Count < 2)
            throw new InvalidOperationException("multiplayer_run_required");
        Prepare();
        seats = run.Players.Select(p => p.NetId).Order().ToArray();
        service = RunManager.Instance.NetService;
    }

    private static void Install()
    {
        var popup = AppDomain.CurrentDomain.GetAssemblies()
            .Select(a => a.GetType("QuickSL.UI.QuickSlPopupService", false)).FirstOrDefault(t => t != null);
        if (popup == null) throw new InvalidOperationException("quicksl_not_loaded");
        MethodInfo Find(string name)
        {
            var m = popup.GetMethod(name, BindingFlags.Static | BindingFlags.Public);
            if (m == null || m.ReturnType != typeof(Task<bool>) || m.GetParameters().Length != 2 ||
                m.GetParameters()[0].ParameterType != typeof(ulong) || m.GetParameters()[1].ParameterType.Name != "PlatformType")
                throw new InvalidOperationException("unsupported_quicksl_signature");
            return m;
        }
        var methods = new[] { Find("ShowClientConfirmationAsync"), Find("ShowHostInitiateConfirmationAsync") };
        var patch = new Harmony(PatchId);
        try
        {
            foreach (var m in methods) patch.Patch(m, prefix: new HarmonyMethod(typeof(QuickSlConsent), nameof(Consent)));
            installed = true;
        }
        catch
        {
            foreach (var m in methods) patch.Unpatch(m, HarmonyPatchType.Prefix, PatchId);
            throw;
        }
    }

    internal static bool ApproveIncoming(bool clientPrompt, NetGameType type, ulong local,
        ulong sender, ulong[] members)
    {
        if (type != (clientPrompt ? NetGameType.Client : NetGameType.Host)) return false;
        // QuickSL 1.9.2 uses zero for an initiation by the connected host.
        return sender == 0 ? clientPrompt : sender != local && members.Contains(sender);
    }

    private static bool Consent(MethodBase __originalMethod, ulong __0, ref Task<bool> __result)
    {
        if (!Enabled) return true;
        var net = RunManager.Instance.NetService;
        bool client = __originalMethod.Name == "ShowClientConfirmationAsync";
        if (!ApproveIncoming(client, net.Type, net.NetId, __0, seats)) return true;
        Log.Info("[Sts2CoopPlayer] Approved incoming QuickSL vote for local seat.");
        __result = Task.FromResult(true);
        return false;
    }
}
