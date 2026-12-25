namespace Sts2CoopPlayer;

// Indices always refer to the original observation. No shifting indices between plays.
internal static class SequenceRules
{
    public static void Validate(string[]? keys, IReadOnlyDictionary<string,int> available)
    {
        if (keys == null || keys.Length == 0) throw new InvalidOperationException("empty_sequence");
        var cards = new HashSet<int>();
        for (int i = 0; i < keys.Length; i++)
        {
            if (keys[i] == "e" && i == keys.Length - 1) continue;
            if (string.IsNullOrEmpty(keys[i]) || !available.TryGetValue(keys[i], out var index))
                throw new InvalidOperationException("unknown_card_or_target");
            if (!cards.Add(index)) throw new InvalidOperationException("duplicate_card");
        }
    }
}
