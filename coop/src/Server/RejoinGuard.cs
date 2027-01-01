namespace Sts2CoopPlayer;

// Memory only. Never put a seed, platform ID, or the saved run itself in a bridge frame.
// The active lobby may still be waiting for peers. Compare the *saved* roster in seat order.
internal sealed class RejoinGuard(ulong host, ulong self, string seed, string mode, int ascension,
    (ulong Id, string Character)[] seats)
{
    internal bool IsHost(ulong id) => id == host;

    internal bool Matches(ulong currentHost, ulong currentSelf, string savedSeed,
        string savedMode, int savedAscension, IEnumerable<(ulong Id, string Character)> savedSeats) =>
        host != self && seats.Length >= 2 && seats.Any(p => p.Id == self) && seats.Any(p => p.Id == host)
        && host == currentHost && self == currentSelf && !string.IsNullOrEmpty(seed) && seed == savedSeed
        && mode == savedMode && ascension == savedAscension && seats.SequenceEqual(savedSeats);

    // A network popup can bind Yes to feedback instead of OK. Allow only the exact
    // localized host-quit dialog with a single native OK, never a general confirmation.
    internal static bool HostLeft(string? title, string? body, string? yesText, bool? reports,
        bool singleOk, string expectedTitle, string expectedBody, string expectedOk) =>
        reports == false && singleOk && !string.IsNullOrWhiteSpace(expectedTitle)
        && !string.IsNullOrWhiteSpace(expectedBody) && !string.IsNullOrWhiteSpace(expectedOk)
        && title == expectedTitle && body == expectedBody && yesText == expectedOk;
}
