using System.Text;
using Godot;
using MegaCrit.Sts2.Core.Logging;
using GFile = Godot.FileAccess;

namespace Sts2ModelPlayer;

// Do not load textures to measure them. Only consider large animation sheets in mod packs.
internal static class HeadlessAtlases
{
    private static readonly List<ImageTexture> KeepAlive = new();
    private static readonly HashSet<string> Folders = new(StringComparer.OrdinalIgnoreCase)
        { "atlas", "atlases", "spritesheets", "spritesheet", "animations" };

    internal static void Schedule(SceneTree tree)
    {
        if (DisplayServer.GetName() != "headless")
        {
            Log.Warn("[LiteAtlases] Windowed session, keeping textures.");
            return;
        }
        tree.ProcessFrame += ApplyOnce;
        void ApplyOnce()
        {
            tree.ProcessFrame -= ApplyOnce;
            try
            {
                string mods = Path.Combine(Path.GetDirectoryName(Godot.OS.GetExecutablePath())!, "mods");
                Apply(Directory.EnumerateDirectories(mods).SelectMany(dir => Directory.EnumerateFiles(dir, "*.pck")));
            }
            catch (Exception e) { Log.Warn($"[LiteAtlases] Scan stopped: {e.Message}"); }
        }
    }

    // Godot 4.5 PCK v3: read only the index, never extract files. Unsupported or
    // encrypted directories are left untouched. All asset reads use the mounted VFS.
    internal static HashSet<string> Index(Stream stream)
    {
        using var reader = new BinaryReader(stream, Encoding.UTF8, leaveOpen: true);
        if (reader.ReadUInt32() != 0x43504447 || reader.ReadUInt32() != 3) return [];
        stream.Position = 20;
        if ((reader.ReadUInt32() & 1) != 0) return [];
        stream.Position = 32;
        long offset = reader.ReadInt64();
        if (offset < 40 || offset > stream.Length - 4) return [];
        stream.Position = offset;
        uint count = reader.ReadUInt32();
        if (count > 250000 || count > (stream.Length - stream.Position) / 40) return [];
        var result = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < count; i++)
        {
            int length = reader.ReadInt32();
            if (length is < 1 or > 4096 || stream.Length - stream.Position < length + 36) return [];
            string name = Encoding.UTF8.GetString(reader.ReadBytes(length)).TrimEnd('\0');
            stream.Position += 32;
            if (reader.ReadUInt32() != 0 || name.IndexOfAny([':', '\\', '\0']) >= 0 ||
                name.StartsWith('/') || name.Contains("..", StringComparison.Ordinal)) continue;
            if (name.EndsWith(".png.import", StringComparison.Ordinal) && name.Split('/').Any(Folders.Contains)
                || name.StartsWith(".godot/imported/", StringComparison.Ordinal) && name.EndsWith(".ctex", StringComparison.Ordinal))
                result.Add("res://" + name);
        }
        return result;
    }

    internal static (int Width, int Height)? Measure(string import, HashSet<string> index)
    {
        if (!GFile.FileExists(import)) return null;
        using var meta = GFile.Open(import, GFile.ModeFlags.Read);
        if (meta == null || meta.GetLength() is 0 or > 16384) return null;
        var lines = meta.GetAsText().TrimEnd('\0').Split('\n', StringSplitOptions.TrimEntries);
        if (!lines.Contains("type=\"CompressedTexture2D\"")) return null;
        string? line = lines.SingleOrDefault(l => l.StartsWith("path=\"", StringComparison.Ordinal));
        if (line == null || line.Length < 9 || !line.EndsWith('"')) return null;
        string texture = line[6..^1];
        if (!texture.StartsWith("res://.godot/imported/", StringComparison.Ordinal) ||
            !texture.EndsWith(".ctex", StringComparison.Ordinal) || !index.Contains(texture) ||
            !GFile.FileExists(texture)) return null;
        using var file = GFile.Open(texture, GFile.ModeFlags.Read);
        if (file == null || file.GetLength() < 36 || file.Get32() != 0x32545347 || file.Get32() != 1) return null;
        int width = (int)file.Get32(), height = (int)file.Get32();
        return width is > 0 and <= 32768 && height is > 0 and <= 32768 && (long)width * height >= 4_194_304
            ? (width, height) : null;
    }

    private static void Apply(IEnumerable<string> packs)
    {
        var candidates = new Dictionary<string, HashSet<string>?>(StringComparer.Ordinal);
        foreach (string pack in packs)
        {
            try
            {
                using var stream = File.OpenRead(pack);
                var names = Index(stream);
                foreach (string name in names.Where(n => n.EndsWith(".png.import", StringComparison.Ordinal)))
                    if (!candidates.TryAdd(name, names)) candidates[name] = null;
            }
            catch (Exception e) { Log.Warn($"[LiteAtlases] Skipping {Path.GetFileName(pack)}: {e.Message}"); }
        }
        using var image = Image.CreateEmpty(2, 2, false, Image.Format.Rgba8);
        image.Fill(Colors.Transparent);
        int eligible = 0, cached = 0;
        foreach (var (import, index) in candidates)
        {
            try
            {
                if (index == null || Measure(import, index) is not { } size) continue;
                eligible++;
                string path = import[..^7];
                if (!ResourceLoader.Exists(path) || ResourceLoader.HasCached(path)) continue;
                var proxy = ImageTexture.CreateFromImage(image);
                proxy.SetSizeOverride(new Vector2I(size.Width, size.Height));
                KeepAlive.Add(proxy);
                proxy.TakeOverPath(path);
                if (ResourceLoader.HasCached(path)) cached++;
            }
            catch (Exception e) { Log.Warn($"[LiteAtlases] Skipping {import}: {e.Message}"); }
        }
        Log.Info($"[LiteAtlases] cached {cached}/{eligible} sheets from {candidates.Count} candidate imports.");
    }
}
