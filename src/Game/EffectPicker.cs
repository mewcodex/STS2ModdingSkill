using Godot;
using MegaCrit.Sts2.Core.Combat;
using MegaCrit.Sts2.Core.Multiplayer.Game;
using MegaCrit.Sts2.Core.Runs;

namespace STS2AIAgent.Game;

internal static partial class GameStateService
{
    // Opt in per process. Only a named, direct child of the scene root can match.
    private static readonly string? EffectPanel =
        System.Environment.GetEnvironmentVariable("STS2_PLAY_EFFECT_PANEL") is string name
        && System.Text.RegularExpressions.Regex.IsMatch(name, @"\A[A-Za-z][A-Za-z0-9_]{0,78}EffectChoice\z")
            ? name : null;

    internal static (Button Button, string Text)[] EffectChoices()
    {
        if (EffectPanel == null || !CombatManager.Instance.IsInProgress
            || RunManager.Instance.NetService.Type != NetGameType.Singleplayer
            || RunManager.Instance.ActionExecutor.CurrentlyRunningAction == null
            || Engine.GetMainLoop() is not SceneTree tree
            || tree.Root.GetNodeOrNull<Control>(EffectPanel) is not { } panel
            || !panel.IsVisibleInTree() || panel.IsQueuedForDeletion() || GetOpenModal() != null)
            return [];

        var choices = new List<(Button, string)>();
        var labels = new HashSet<string>();
        foreach (var b in panel.GetChildren().OfType<Button>())
        {
            if (!b.IsVisibleInTree() || b.IsQueuedForDeletion() || b.Disabled) continue;
            if (b.ToggleMode || b.MouseFilter == Control.MouseFilterEnum.Ignore) return [];
            var text = b.Text;
            if (string.IsNullOrWhiteSpace(text) && b.GetIndex() > 0
                && panel.GetChild(b.GetIndex()-1) is Label label
                && label.IsVisibleInTree() && !label.IsQueuedForDeletion())
                text = label.Text;
            if (string.IsNullOrWhiteSpace(text) || text.Length > 160 || !labels.Add(text.Trim())) return [];
            choices.Add((b, text));
        }
        return choices.Count is >= 2 and <= 16 ? choices.ToArray() : [];
    }
}
