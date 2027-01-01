using System.Text.Json;
using MegaCrit.Sts2.Core.Helpers;
using MegaCrit.Sts2.Core.Logging;
using MegaCrit.Sts2.Core.Modding;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Random;
using MegaCrit.Sts2.Core.Runs;
using MegaCrit.Sts2.Core.Saves;
using MegaCrit.Sts2.Core.Unlocks;

namespace Sts2ModelPlayer;

internal static class SeededOpening
{
    private const string Legacy = "legacy-default";
    private const string FirstVisit = "legacy-first-visit";
    private const string Standard = "standard-discovered-v1";

    internal static string NewSeed(string[] args)
    {
        var input = args.SingleOrDefault(s => s.StartsWith("--fullrun-seed=", StringComparison.Ordinal));
        if (input == null)
        {
            if (Policy != Standard) throw new InvalidOperationException("Legacy replay requires an explicit seed.");
            return SeedHelper.GetRandomSeed();
        }
        var seed = SeedHelper.CanonicalizeSeed(input.Split('=', 2)[1]);
        if (seed.Length is < 1 or > 12 || !seed.All(char.IsAsciiLetterOrDigit))
            throw new ArgumentException("Invalid run seed.");
        return seed;
    }

    private static string Policy => Environment.GetEnvironmentVariable("STS2_PLAY_OPENING") ?? Standard;

    internal static IReadOnlyList<ActModel> SelectActs(string seed)
    {
        if (Policy == Legacy) return ActModel.GetDefaultList();
        // Same independent stream as StartRunLobby.BeginRunLocally with the default random dropdown.
        var rng = new Rng(StringHelper.GetDeterministicHashCode(seed), "act_selection");
        return ActModel.GetRandomList(rng, UnlockState.all, isMultiplayer: false).ToList();
    }

    // Called only by the isolated, single-player launcher. No gameplay RNG is read or advanced here.
    internal static void Prepare(bool resume)
    {
        var root = new DirectoryInfo(Godot.OS.GetUserDataDir());
        var profile = Environment.GetEnvironmentVariable("STS2_PLAY_PROFILE");
        var token = Environment.GetEnvironmentVariable("STS2_PLAY_START_ID");
        if (profile == null || root.Name != profile || !profile.StartsWith("Agent115-", StringComparison.Ordinal)
            || !Guid.TryParseExact(profile[9..], "N", out _) || !Guid.TryParseExact(token, "N", out _))
            throw new InvalidOperationException("Start-Play.ps1 and an isolated profile are required.");
        if (Policy is not (Standard or Legacy or FirstVisit)) throw new InvalidOperationException("Unknown opening policy.");

        if (Policy == Standard)
        {
            // UnlockState.all covers encounters but NOT local act discovery. A fresh profile would
            // force the first unseen alternate act. Preserve that behavior only for FirstVisit replays.
            foreach (var act in ModelDb.ActsByIndex.SelectMany(group => group))
                SaveManager.Instance.Progress.MarkActAsSeen(act.Id);
        }

        // Launch() fires for a new game and for native continue/SL. Publish only identity fields,
        // never the map, room queues, draw order or RNG counters. The launcher checks these before
        // publishing pid.txt or enabling tactical reload.
        void OnStart(RunState state)
        {
            RunManager.Instance.RunStarted -= OnStart;
            var path = Path.Combine(root.FullName, $"sts2-play-{token}.json");
            try
            {
                var player = state.Players.Single();
                var seed = state.Rng.StringSeed;
                var hash = StringHelper.GetDeterministicHashCode(seed);
                if (state.Rng.Seed != hash || player.PlayerRng.Seed != hash)
                    throw new InvalidOperationException("Unexpected run/player seed for single-player slot zero.");
                // A fresh progression file and the in-run unlock snapshot are distinct. Only the
                // snapshot controls boss discovery, first-run rewards and the Wongo carry-in.
                var unlocked = state.UnlockState;
                var tutorial = unlocked.NumberOfRuns == 0 || player.UnlockState.NumberOfRuns == 0;
                var wongo = player.UnlockState.WongoPoints;
                var bossesSeen = ModelDb.Acts.Where(a => a.GetType().Assembly == typeof(ActModel).Assembly)
                    .SelectMany(a => a.BossDiscoveryOrder).All(unlocked.HasSeenEncounter);
                if (!resume && Policy == Standard && (tutorial || wongo != 0 || !bossesSeen))
                    throw new InvalidOperationException("Unexpected first-run, discovery or Wongo carry-in state.");
                var receipt = new
                {
                    pid = Environment.ProcessId, profile, resume, seed, policy = Policy,
                    character = player.Character.Id.Entry, ascension = state.AscensionLevel,
                    standard = state.GameMode == GameMode.Standard && !state.IsCustomGame,
                    first_act = state.Acts[0].Id.Entry, wongo_start = wongo, tutorial, bosses_seen = bossesSeen,
                    mods = ModManager.Mods.Where(m => m.state == ModLoadState.Loaded)
                        .Select(m => new { id = m.manifest?.id, version = m.manifest?.version }).ToArray()
                };
                File.WriteAllText(path + ".tmp", JsonSerializer.Serialize(receipt));
                File.Move(path + ".tmp", path);
                Log.Info($"[FullRunA10] Verified seed={seed} act1={receipt.first_act} policy={Policy} resume={resume} tutorial={tutorial} bossesSeen={bossesSeen} wongoStart={wongo}.");
            }
            catch (Exception error)
            {
                Log.Error($"[FullRunA10] Could not verify native launch: {error}");
                File.WriteAllText(path + ".error", "Native launch verification failed.");
            }
        }
        RunManager.Instance.RunStarted += OnStart;
    }
}
