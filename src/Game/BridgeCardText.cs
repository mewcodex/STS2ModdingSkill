using MegaCrit.Sts2.Core.Entities.Cards;
using MegaCrit.Sts2.Core.Entities.UI;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Nodes.Cards;
using MegaCrit.Sts2.Core.Nodes.Cards.Holders;

namespace STS2AIAgent.Game;

// Display-only supplement. Never refresh the UI or force a target preview.
internal sealed class BridgeCardText(string? request)
{
    private readonly HashSet<string> _slots = new((request ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries)
        .Take(64), StringComparer.Ordinal);
    public Dictionary<string, object> Entries { get; } = new();

    public void Read(string zone, int index, CardModel card, NCardHolder? holder = null, bool reward = false)
    {
        if (!reward && _slots.Count == 1 && _slots.Contains("reward")) return;
        var slot = zone + index;
        if (!_slots.Contains(slot) && !(reward && _slots.Contains("reward"))) return;
        string? text = null;
        var source = "pile";
        try
        {
            var node = holder?.CardNode;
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
