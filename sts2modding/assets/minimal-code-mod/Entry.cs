using HarmonyLib;
using MegaCrit.Sts2.Core.Logging;
using MegaCrit.Sts2.Core.Modding;

namespace ExampleMod;

[ModInitializer(nameof(Initialize))]
public static class Entry
{
    public static void Initialize()
    {
        var assembly = typeof(Entry).Assembly;
        new Harmony("example.ExampleMod").PatchAll(assembly);
        Log.Info($"[ExampleMod 0.1.0] Initialized from {assembly.Location}");
    }
}
