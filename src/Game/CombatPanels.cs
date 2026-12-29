using MegaCrit.Sts2.Core.Entities.Creatures;
using MegaCrit.Sts2.Core.Entities.Players;
using MegaCrit.Sts2.Core.Logging;
using STS2AIAgent.Game;

namespace Sts2ModelPlayer;

// Register on the game thread during mod initialization. The callback only observes
// the visible UI. Action closures live on a single revalidated frame, never in JSON.
public static class CombatPanels
{
    private static readonly Dictionary<string, Action<Player, Panel>> Providers = new()
    {
        ["no7.virtues"] = No7Panel.Read
    };
    private static readonly HashSet<string> Warned = new();

    public static void Register(string id, Action<Player, Panel> read)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(id);
        ArgumentNullException.ThrowIfNull(read);
        Providers.Add(id, read);
    }

    public sealed class Panel
    {
        internal readonly List<object> Gauges = new(), Buttons = new();
        internal readonly List<(object Args, Func<bool> Invoke)> Choices = new();
        private readonly HashSet<string> ids = new();
        private readonly string panel;
        private readonly Player owner;
        private readonly IReadOnlyList<Creature> enemies;

        internal Panel(string id, Player player, IReadOnlyList<Creature> units)
            => (panel, owner, enemies) = (id, player, units);

        public void Gauge(string id, string name, int value, int? maximum = null)
        {
            Unique(id);
            Gauges.Add(new { id, name, value, maximum });
        }

        public void Button(string id, string name, string description, bool ready, Func<bool> activate)
        {
            Unique(id);
            Buttons.Add(new { id, name, description, ready, targeted = false });
            if (ready) Choices.Add((new { panel, button = id }, activate));
        }

        public void TargetButton(string id, string name, string description, bool ready,
            Predicate<Creature> accepts, Func<Creature, bool> activate)
        {
            Unique(id);
            Buttons.Add(new { id, name, description, ready, targeted = true });
            if (!ready) return;
            for (int i = -1; i < enemies.Count; i++)
            {
                var unit = i == -1 ? owner.Creature : enemies[i];
                if (!unit.IsAlive || !accepts(unit)) continue;
                Choices.Add((new { panel, button = id, target_index = i },
                    () => unit.IsAlive && accepts(unit) && activate(unit)));
            }
        }

        private void Unique(string id)
        {
            ArgumentException.ThrowIfNullOrWhiteSpace(id);
            if (!ids.Add(id)) throw new ArgumentException("Duplicate panel element ID");
        }
    }

    internal static void Capture(BridgeFrame frame, Player player, IReadOnlyList<Creature> enemies)
    {
        var views = new List<object>();
        foreach (var (id, read) in Providers)
        {
            var panel = new Panel(id, player, enemies);
            try { read(player, panel); }
            catch (Exception e)
            {
                if (Warned.Add(id)) Log.Warn($"[CombatPanels] {id}: {e.GetBaseException().Message}");
                views.Add(new { id, unavailable = true });
                continue;
            }
            if (panel.Gauges.Count == 0 && panel.Buttons.Count == 0) continue;
            views.Add(new { id, gauges = panel.Gauges, buttons = panel.Buttons });
            foreach (var (args, invoke) in panel.Choices)
                frame.Add("panel_action", "panel_action", args, activate: invoke);
        }
        if (views.Count > 0) frame.raw!["combat_panels"] = views;
    }
}
