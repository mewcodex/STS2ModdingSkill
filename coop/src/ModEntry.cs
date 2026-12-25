using MegaCrit.Sts2.Core.Logging;
using MegaCrit.Sts2.Core.Modding;
using STS2AIAgent.Game;

namespace Sts2CoopPlayer;

[ModInitializer(nameof(Initialize))]
public static class ModEntry
{
    private static ModelBridgeServer? _server;
    public static void Initialize()
    {
        // An ordinary teammate can load the matching mod without starting a listener.
        if (_server != null || (!Godot.OS.GetCmdlineArgs().Contains("--coop-bridge") &&
            !Godot.OS.GetCmdlineUserArgs().Contains("--coop-bridge") &&
            Environment.GetEnvironmentVariable("STS2_COOP_ENABLE") != "1")) return;
        GameThread.Initialize();
        try
        {
            _server = new ModelBridgeServer();
            _server.Start();
            AppDomain.CurrentDomain.ProcessExit += (_, _) => _server?.Dispose();
            Log.Info($"[Sts2CoopPlayer] Local seat only. PID {Environment.ProcessId}. Input disarmed.");
        }
        catch (Exception e)
        {
            _server?.Dispose();
            _server = null;
            Log.Error($"[Sts2CoopPlayer] Bridge disabled: {e.GetType().Name}");
        }
    }
}
