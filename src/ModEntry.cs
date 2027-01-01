using MegaCrit.Sts2.Core.Logging;
using MegaCrit.Sts2.Core.Modding;
using STS2AIAgent.Game;

namespace Sts2ModelPlayer;

[ModInitializer(nameof(Initialize))]
public static class ModEntry
{
    private static ModelBridgeServer? _server;
    public static void Initialize()
    {
        if (_server != null) return;
        GameThread.Initialize();
        string[] args = Godot.OS.GetCmdlineArgs();
        if (args.Contains("--agent-a10") || args.Contains("--agent-a10-resume"))
        {
            if (args.Contains("--agent-lite-atlases"))
                HeadlessAtlases.Schedule((Godot.SceneTree)Godot.Engine.GetMainLoop());
            StartA10(args.Contains("--agent-a10-resume"));
        }
        _server = new ModelBridgeServer();
        _server.Start();
        AppDomain.CurrentDomain.ProcessExit += (_, _) => _server?.Dispose();
        Log.Info("[Sts2ModelPlayer] GUI bridge ready; control disarmed. No solver or language model.");
    }

    private static async void StartA10(bool resume)
    {
        var tree = (Godot.SceneTree)Godot.Engine.GetMainLoop();
        try
        {
            while (MegaCrit.Sts2.Core.Nodes.NGame.Instance?.MainMenu?.IsNodeReady() != true)
                await tree.ToSignal(tree, Godot.SceneTree.SignalName.ProcessFrame);
            SeededOpening.Prepare(resume);
            MegaCrit.Sts2.Core.Saves.SaveManager.Instance.SetFtuesEnabled(false);
            MegaCrit.Sts2.Core.Saves.SaveManager.Instance.PrefsSave.FastMode = MegaCrit.Sts2.Core.Settings.FastModeType.Fast;
            Godot.Engine.TimeScale = 5; Godot.Engine.MaxFps = 60;
            if (resume)
            {
                var menu = MegaCrit.Sts2.Core.Nodes.NGame.Instance.MainMenu!;
                var button = GameStateService.GetMainMenuContinueButton(menu) ?? throw new InvalidOperationException("No A10 save available");
                Log.Info("[FullRunA10] Continuing the isolated native save with faster animations.");
                button.ForceClick();
                return;
            }
            var id = Environment.GetEnvironmentVariable("STS2_PLAY_CHARACTER");
            var available = MegaCrit.Sts2.Core.Models.ModelDb.AllCharacters.ToArray();
            Log.Info("[FullRunA10] Characters: " + string.Join(", ", available.Select(x => x.Id.Entry)));
            var character = available.SingleOrDefault(x => string.Equals(x.Id.Entry, id, StringComparison.OrdinalIgnoreCase))
                ?? throw new InvalidOperationException("Character unavailable. Check character ID and dependencies.");
            var seed = SeededOpening.NewSeed(Godot.OS.GetCmdlineArgs());
            var acts = SeededOpening.SelectActs(seed);
            var player = MegaCrit.Sts2.Core.Entities.Players.Player.CreateForNewRun(
                character, MegaCrit.Sts2.Core.Unlocks.UnlockState.all, 1);
            Log.Info($"[FullRunA10] Starting standard A10 from Neow, seed={seed}.");
            var run = await MegaCrit.Sts2.Core.Nodes.NGame.Instance.StartNewSingleplayerRun(
                player, true, acts, [],
                seed, MegaCrit.Sts2.Core.Runs.GameMode.Standard, false, ascensionLevel: 10);
            Log.Info($"[FullRunA10] Started ascension={run.AscensionLevel}.");
        }
        catch (Exception error)
        {
            Log.Error($"[FullRunA10] {error}");
            if (Environment.GetEnvironmentVariable("STS2_PLAY_START_ID") != null) tree.Quit(1);
        }
    }
}
