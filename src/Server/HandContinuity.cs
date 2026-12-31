namespace Sts2ModelPlayer;

// Only adjacent, visible decisions. Object references never leave the game process.
internal sealed record HandOrder(object[] Cards, object[] Targets)
{
    public bool SameAs(HandOrder next) =>
        Targets.SequenceEqual(next.Targets, ReferenceEqualityComparer.Instance)
        && Cards.SequenceEqual(next.Cards, ReferenceEqualityComparer.Instance);

    // Return the new positions of the original, unplayed cards in their original order.
    // A replacement (even a visually identical copy), a reorder or a target change stops the chain.
    public int[]? RemainingSlots(HandOrder next, int played)
    {
        if ((uint)played >= Cards.Length
            || !Targets.SequenceEqual(next.Targets, ReferenceEqualityComparer.Instance)
            || Cards.Distinct(ReferenceEqualityComparer.Instance).Count() != Cards.Length
            || next.Cards.Distinct(ReferenceEqualityComparer.Instance).Count() != next.Cards.Length)
            return null;
        var slots = new int[Cards.Length - 1];
        int found = 0;
        for (int i = 0; i < next.Cards.Length; i++)
        {
            if (ReferenceEquals(next.Cards[i], Cards[played])) return null;
            if (found < slots.Length && ReferenceEquals(next.Cards[i], Cards[found < played ? found : found + 1]))
                slots[found++] = i;
        }
        return found == slots.Length ? slots : null;
    }
}

internal sealed record HandContinuity(long Revision, string Combat, HandOrder Order, int? Played)
{
    public long? RetainedFrom(HandOrder next) =>
        Played is null && Order.SameAs(next) ? Revision : null;

    public object? PlayStep(HandOrder next) => Played is int slot
        ? new { from_revision = Revision, kept_slots = Order.RemainingSlots(next, slot) } : null;
}
