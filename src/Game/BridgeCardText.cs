using MegaCrit.Sts2.Core.Entities.Cards;
using MegaCrit.Sts2.Core.Entities.Creatures;
using MegaCrit.Sts2.Core.HoverTips;
using MegaCrit.Sts2.Core.Entities.UI;
using MegaCrit.Sts2.Core.Entities.Players;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Nodes.Cards;
using MegaCrit.Sts2.Core.Nodes.Cards.Holders;
using MegaCrit.Sts2.Core.Nodes.Screens.ScreenContext;

namespace STS2AIAgent.Game;

// Display-only supplement. Never refresh the UI or force a target preview.
internal sealed class BridgeCardText(string? request)
{
    private readonly HashSet<string> _slots = new((request ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries)
        .Take(64), StringComparer.Ordinal);
    public Dictionary<string, object> Entries { get; } = new();

    public void ReadPowers(Creature unit, int owner)
    {
        if (!_slots.Contains("power")) return;
        var index = -1;
        foreach (var power in unit.Powers)
        {
            index++;
            try
            {
                if (!power.IsVisible || power.HoverTips.FirstOrDefault() is not HoverTip tip ||
                    string.IsNullOrWhiteSpace(tip.Description)) continue;
                Entries[$"power.{owner}.{index}"] = new {
                    id = power.Id.ToString(), title = tip.Title, text = tip.Description, source = "tooltip"
                };
            }
            catch (Exception) { /* Keep the icon counter even when a mod cannot build its tooltip. */ }
        }
    }

    public void ReadTooltips(Player player, IScreenContext? shop = null)
    {
        foreach (var slot in _slots)
        {
            int prefix = shop == null ? 1 : 2;
            if (slot.Length <= prefix || (shop != null && slot[0] != 's') || slot[prefix - 1] is not ('r' or 'p') ||
                !int.TryParse(slot.AsSpan(prefix), out var index) || index < 0) continue;
            try
            {
                AbstractModel? model;
                if (shop == null)
                    model = slot[0] == 'p' ? player.PotionSlots.ElementAtOrDefault(index)
                        : player.Relics.ElementAtOrDefault(index);
                else if (slot[1] == 'p')
                    model = GameStateService.GetMerchantPotionEntries(shop).ElementAtOrDefault(index)
                        is { IsStocked: true } potion ? potion.Model : null;
                else
                    model = GameStateService.GetMerchantRelicEntries(shop).ElementAtOrDefault(index)
                        is { IsStocked: true } relic ? relic.Model : null;
                if (model == null) continue;
                var tip = model is PotionModel p ? p.HoverTip : ((RelicModel)model).HoverTip;
                if (!string.IsNullOrWhiteSpace(tip.Description))
                    Entries[slot] = new { id = model.Id.ToString(), title = tip.Title, text = tip.Description, source = "tooltip" };
            }
            catch (Exception) { /* Some mods lack a formatted tooltip. Keep the public ID and variables. */ }
        }
    }

    public void Read(string zone, int index, CardModel card, NCardHolder? holder = null, bool reward = false,
        NCard? displayNode = null)
    {
        if (!reward && _slots.Count == 1 && _slots.Contains("reward")) return;
        var slot = zone + index;
        if (!_slots.Contains(slot) && !(reward && _slots.Contains("reward"))) return;
        string? text = null;
        var source = "pile";
        try
        {
            var node = holder?.CardNode ?? displayNode;
            if (node == null && card.Pile?.Type == PileType.Hand)
                node = NCard.FindOnTable(card);
            if (node != null && Godot.GodotObject.IsInstanceValid(node)
                && ReferenceEquals(node.Model, card) && node.IsVisibleInTree())
            {
                if (node.Visibility != ModelVisibility.Visible) return;
                var label = node.GetNodeOrNull<Godot.RichTextLabel>("%DescriptionLabel");
                if (label != null && label.IsVisibleInTree()) text = label.Text;
                source = "label";
            }
        }
        catch (Exception) { /* A view can be detached during a transition. */ }
        if (string.IsNullOrWhiteSpace(text))
        {
            try
            {
                text = card.GetDescriptionForPile(card.Pile?.Type ?? PileType.None);
                source = "pile";
            }
            catch (Exception) { return; }
        }
        if (!string.IsNullOrWhiteSpace(text))
            Entries[slot] = new { id = card.Id.ToString(), text, source };
    }
}
