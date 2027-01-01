namespace Sts2CoopPlayer;

// Compare two visible hands only. Never return object IDs or look in a pile.
// New draws are not addressable by the old plan. Retargeting is not allowed.
internal sealed class HandReceipt(string requestId, object combat, object[] before,
    object[] enemies, int played, long at)
{
    public sealed record Match(string request_id, int[] slots);

    public Match? Resolve(object? current, object[]? hand, object[]? targets, long now)
    {
        if (!ReferenceEquals(current, combat) || now - at > 30_000 || hand == null || targets == null ||
            !enemies.SequenceEqual(targets, ReferenceEqualityComparer.Instance) ||
            played < 0 || played >= before.Length ||
            hand.Distinct(ReferenceEqualityComparer.Instance).Count() != hand.Length ||
            before.Distinct(ReferenceEqualityComparer.Instance).Count() != before.Length)
            return null;
        var slots = before.Select(card => Array.FindIndex(hand, x => ReferenceEquals(card, x))).ToArray();
        if (slots[played] != -1 || slots.Count(i => i < 0) != 1) return null;
        return new Match(requestId, slots);
    }
}
