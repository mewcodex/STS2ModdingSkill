using System.Collections;
using System.Reflection;

namespace Sts2ModelPlayer;

// Optional AutoAnthony/Chaos metadata. Only declared effect fields and primitive
// values can cross the boundary; never serialize arbitrary reflected objects.
internal static class RuntimeEffectProjection
{
    private static object? Read(object? value, string name) => value?.GetType()
        .GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.GetValue(value);

    private static object? Scalar(object? value) => value switch {
        null => null,
        string or bool or byte or short or int or long or float or double or decimal => value,
        Enum e => e.ToString(),
        _ => null,
    };

    private static Dictionary<string, object?>? Fields(object? value, params string[] names)
    {
        if (value == null) return null;
        return names.ToDictionary(name => string.Concat(name.Select((c, i) =>
            i > 0 && char.IsUpper(c) ? "_" + char.ToLowerInvariant(c) : char.ToLowerInvariant(c).ToString())),
            name => Scalar(Read(value, name)));
    }

    public static object[]? Build(object card)
    {
        try
        {
            if (Read(Read(card, "Generated"), "Operations") is not IEnumerable operations) return null;
            var result = new List<object>();
            foreach (var operation in operations)
            {
                var spec = Read(operation, "RuntimeSpec");
                var row = Fields(spec, "SchemaVersion", "Opcode", "Variant", "Target", "SourceZone", "DestinationZone", "CardFilter");
                if (row == null) continue;
                row["flags"] = Read(spec, "Flags") is IEnumerable flags
                    ? flags.Cast<object>().Select(Scalar).Where(v => v is string).ToArray() : Array.Empty<object>();
                row["values"] = Read(spec, "Values") is IEnumerable slots ? slots.Cast<object>().Select(slot =>
                    Fields(slot, "Id", "BaseValue", "Source", "Offset", "Upgradable", "Explicit"))
                    .OfType<Dictionary<string, object?>>().Cast<object>().ToArray() : Array.Empty<object>();
                row["condition"] = Fields(Read(spec, "Condition"), "Kind", "Subject", "ValueSlot");
                row["trigger"] = Fields(Read(spec, "Trigger"), "Kind", "Lifetime", "ThresholdSlot", "DurationSlot");
                result.Add(row);
            }
            return result.Count == 0 ? null : result.ToArray();
        }
        catch { return null; } // Native/unrecognised custom cards use the Python catalog/numeric fallback.
    }
}
