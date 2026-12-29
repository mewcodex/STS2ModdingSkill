using System.Reflection;
using MegaCrit.Sts2.Core.Entities.Creatures;
using MegaCrit.Sts2.Core.Entities.Players;
using MegaCrit.Sts2.Core.HoverTips;

namespace Sts2ModelPlayer;

// Bind only the optional mod's own display/legality and native queue entry points.
internal static class No7Panel
{
    private static readonly Lazy<Api?> Binding = new(() =>
    {
        var assembly = AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(a =>
            string.Equals(a.GetName().Name, "no7CharSts2", StringComparison.OrdinalIgnoreCase));
        return assembly == null ? null : new Api(assembly);
    });

    public static void Read(Player player, CombatPanels.Panel panel) => Binding.Value?.Read(player, panel);

    private sealed class Api
    {
        private const BindingFlags Flags = BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
        private readonly Type kind, target;
        private readonly int maximum;
        private readonly MethodInfo visible, charges, get, unlocked, ready, group, allowed, tip, activate;
        private readonly PropertyInfo busy;

        public Api(Assembly assembly)
        {
            Type Find(string name) => assembly.GetType("No7." + name, true)!;
            var service = Find("ChargeBar.No7ChargeBarService");
            var state = Find("ChargeBar.No7ChargeBarCombatState");
            kind = Find("ChargeBar.No7VirtueKind");
            target = Find("ChargeBar.No7VirtueTarget");
            maximum = (int)Find("ChargeBar.No7ChargeBarRules").GetField("MaxCharges", Flags)!.GetRawConstantValue()!;
            var p = typeof(Player);
            MethodInfo Bind(Type type, string name, params Type[] args) =>
                type.GetMethod(name, Flags, null, args, null) ?? throw new MissingMethodException(type.FullName, name);
            visible = Bind(service, "ShouldDisplayVirtueBar", p);
            charges = Bind(service, "GetCharges", p);
            get = Bind(service, "TryGet", p, state.MakeByRefType());
            busy = state.GetProperty("VirtueUseInProgress")!;
            unlocked = Bind(service, "IsVirtueUnlocked", p, kind);
            ready = Bind(service, "IsVirtueReady", p, kind);
            group = Bind(Find("Relics.No7MemoRelicFamily"), "HasGroupPurifyAt6", p);
            allowed = Bind(Find("Ui.No7CombatUiGuard"), "AllowsPanelInteraction");
            tip = Bind(Find("ChargeBar.No7VirtueHoverTips"), "For", kind, p);
            activate = Bind(service, "TryActivateVirtue", p, kind, target);
        }

        public void Read(Player player, CombatPanels.Panel panel)
        {
            if (!(bool)visible.Invoke(null, [player])!) return;
            object?[] args = [player, null];
            if (!(bool)get.Invoke(null, args)!) return;
            panel.Gauge("charges", "净化", (int)charges.Invoke(null, [player])!, maximum);
            bool enabled = !(bool)busy.GetValue(args[1])! && (bool)allowed.Invoke(null, null)!;
            foreach (object key in Enum.GetValues(kind))
            {
                if (!(bool)unlocked.Invoke(null, [player, key])!) continue;
                string id = key.ToString()!;
                var text = (HoverTip)tip.Invoke(null, [key, player])!;
                bool canUse = enabled && (bool)ready.Invoke(null, [player, key])!;
                bool Use(Creature? unit)
                {
                    var choice = Activator.CreateInstance(target, new object?[] { null, unit });
                    return (bool)activate.Invoke(null, [player, key, choice])!;
                }
                if (id == "At6" && !(bool)group.Invoke(null, [player])!)
                    panel.TargetButton(id, text.Title ?? id, text.Description, canUse, c => c.IsAlive, Use);
                else
                    panel.Button(id, text.Title ?? id, text.Description, canUse, () => Use(null));
            }
        }
    }
}
