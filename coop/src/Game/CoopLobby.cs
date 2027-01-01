using System.Reflection;
using Godot;
using MegaCrit.Sts2.Core.Localization;
using MegaCrit.Sts2.Core.Multiplayer;
using MegaCrit.Sts2.Core.Multiplayer.Game;
using MegaCrit.Sts2.Core.Multiplayer.Game.Lobby;
using MegaCrit.Sts2.Core.Nodes.CommonUi;
using MegaCrit.Sts2.Core.Nodes.GodotExtensions;
using MegaCrit.Sts2.Core.Nodes.Screens.CharacterSelect;
using MegaCrit.Sts2.Core.Nodes.Screens.MainMenu;
using MegaCrit.Sts2.Core.Nodes.Screens.ScreenContext;
using MegaCrit.Sts2.Core.Platform;
using MegaCrit.Sts2.Core.Platform.Steam;
using MegaCrit.Sts2.Core.Runs;
using Sts2CoopPlayer;

namespace STS2AIAgent.Game;

internal static partial class GameStateService
{
    private static RejoinGuard? previousRun;
    private static WeakReference<RunState>? observedRun;
    private const BindingFlags LobbyFields = BindingFlags.NonPublic | BindingFlags.Instance;

    private static void ForgetClientRun()
    {
        previousRun = null;
        observedRun = null;
    }

    private static void RememberClientRun(RunState run)
    {
        if (observedRun != null && observedRun.TryGetTarget(out var old) && ReferenceEquals(old, run)) return;
        observedRun = new(run);
        previousRun = RunManager.Instance.NetService is NetClientGameService client && client.IsConnected
            ? new RejoinGuard(client.HostNetId, client.NetId, run.Rng.StringSeed, run.GameMode.ToString(),
                run.AscensionLevel, run.Players.Select(p => (p.NetId, p.Character.Id.Entry)).ToArray())
            : null;
    }

    private static NPopupYesNoButton? HostLeftButton(NErrorPopup popup)
    {
        if (popup.GetType() != typeof(NErrorPopup) || !popup.IsVisibleInTree() || popup.IsQueuedForDeletion()
            || popup.GetNodeOrNull<NVerticalPopup>("VerticalPopup") is not { } panel
            || panel.YesButton is not { IsEnabled: true, IsYes: true } ok || !ok.IsVisibleInTree()
            || ok.IsQueuedForDeletion() || ok.GetNodeOrNull<Label>("%Label") is not { } label) return null;
        var type = typeof(NErrorPopup);
        var cancel = type.GetField("_cancel", LobbyFields);
        var single = cancel != null && cancel.GetValue(popup) == null &&
            panel.NoButton != null && !panel.NoButton.IsVisibleInTree();
        string Text(string key) => new LocString("main_menu_ui", key).GetFormattedText();
        return RejoinGuard.HostLeft(type.GetField("_title", LobbyFields)?.GetValue(popup) as string,
            type.GetField("_body", LobbyFields)?.GetValue(popup) as string, label.Text,
            type.GetField("_showReportBugButton", LobbyFields)?.GetValue(popup) as bool?,
            single, Text("NETWORK_ERROR.header"), Text("NETWORK_ERROR.QUIT.body"), Text("GENERIC_POPUP.ok"))
            ? ok : null;
    }

    private static BridgeFrame BuildLobbyFrame()
    {
        var f = new BridgeFrame { reason = "waiting_for_multiplayer_menu" };
        if (GetOpenModal() is { } modal)
        {
            f.reason = "manual_modal_required";
            if (previousRun != null && modal is NErrorPopup error && HostLeftButton(error) is { } ok)
            {
                f.Identities.Add(error);
                f.screen = "DISCONNECTED";
                f.raw = new() { ["decision"] = "coop_lobby", ["rejoin_available"] = true, ["disconnect"] = "host_left" };
                Button(ok, "ack_host_left");
                if (f.options.Count != 0) f.reason = "decision_available";
            }
            return f;
        }
        var screen = ActiveScreenContext.Instance?.GetCurrentScreen();
        if (screen is not Control root || !root.IsVisibleInTree() || root.IsQueuedForDeletion()) return f;
        f.Identities.Add(root);
        f.raw = new() { ["decision"] = "coop_lobby", ["rejoin_available"] = previousRun != null };
        void Button(NClickableControl? button, string action, object? args = null, Action? select = null)
        {
            if (button == null || button.IsQueuedForDeletion() || !button.IsVisibleInTree() || !button.IsEnabled) return;
            f.Identities.Add(button);
            f.options.Add(new BridgeOption($"choice-{f.options.Count}",
                new { cmd = "action", action, args = args ?? new { } }, new ActionRequest { action = action })
                { MenuAction = select ?? (() => button.ForceClick()) });
        }
        switch (screen)
        {
            case NMainMenu menu when !menu.SubmenuStack.SubmenusOpen && SteamInitializer.Initialized:
                f.screen = "MAIN_MENU";
                Button(menu.GetNodeOrNull<NMainMenuTextButton>("MainMenuTextButtons/MultiplayerButton"), "open_multiplayer");
                break;
            case NMultiplayerSubmenu multi when SteamInitializer.Initialized:
                f.screen = "MULTIPLAYER";
                Button(multi.GetNodeOrNull<NClickableControl>("ButtonContainer/JoinButton"), "open_friends");
                break;
            case NJoinFriendScreen friends when SteamInitializer.Initialized:
                f.screen = "FRIENDS";
                if (friends.GetNodeOrNull<Control>("%LoadingOverlay")?.IsVisibleInTree() != false ||
                    friends.GetNodeOrNull<Control>("%LoadingIndicator")?.IsVisibleInTree() != false)
                {
                    f.reason = "waiting_for_friends_or_join";
                    return f;
                }
                foreach (var b in friends.GetNode<Control>("%ButtonContainer").GetChildren().OfType<NJoinFriendButton>())
                {
                    var name = PlatformUtil.GetPlayerName(PlatformUtil.PrimaryPlatform, b.PlayerId);
                    if (!string.IsNullOrWhiteSpace(name))
                        Button(b, "join_friend", new { name, previous_host = previousRun?.IsHost(b.PlayerId) == true });
                }
                Button(friends.GetNodeOrNull<NJoinFriendRefreshButton>("%RefreshButton"), "refresh_friends");
                break;
            case NCharacterSelectScreen chars when chars.Lobby is { } lobby &&
                lobby.NetService.IsConnected && lobby.NetService.Type is NetGameType.Client or NetGameType.Host:
                f.screen = "CHARACTER_SELECT";
                f.Identities.Add(lobby);
                f.raw["network_role"] = lobby.NetService.Type.ToString();
                f.raw["self_slot"] = lobby.LocalPlayer.slotId;
                f.raw["ascension"] = lobby.Ascension;
                f.raw["team"] = lobby.Players.OrderBy(p => p.slotId).Select(p => new {
                    slot = p.slotId, self = p.id == lobby.LocalPlayer.id, ready = p.isReady,
                    name = PlatformUtil.GetPlayerName(lobby.NetService.Platform, p.id),
                    character = p.character?.Id.Entry
                }).ToArray();
                if (lobby.IsAboutToBeginGame()) { f.reason = "starting_multiplayer"; return f; }
                if (lobby.LocalPlayer.isReady)
                    Button(GetCharacterUnreadyButton(chars), "unready");
                else
                {
                    foreach (var b in GetCharacterSelectButtons(chars))
                        if (!b.IsLocked && !b.IsRandom && b.Character != null)
                            Button(b, "select_character", new { character = b.Character.Id.Entry,
                                name = b.Character.Title.GetFormattedText() }, () => b.Select());
                    Button(GetCharacterEmbarkButton(chars), "ready");
                }
                break;
            case NMultiplayerLoadGameScreen load:
                f.screen = "LOAD_MULTIPLAYER";
                if (typeof(NMultiplayerLoadGameScreen).GetField("_runLobby", LobbyFields)?.GetValue(load)
                    is not LoadRunLobby saved || !saved.NetService.IsConnected)
                {
                    f.reason = "waiting_for_saved_lobby";
                    return f;
                }
                var net = saved.NetService;
                var game = saved.Run;
                var self = game.Players.FindIndex(p => p.NetId == net.NetId);
                if (self < 0 || !saved.PlayerIds.Contains(net.NetId) || game.Players.Any(p => p.CharacterId == null))
                {
                    f.reason = "waiting_for_saved_seat";
                    return f;
                }
                var me = game.Players[self];
                bool? same = net is NetClientGameService peer ? previousRun?.Matches(peer.HostNetId,
                    peer.NetId, game.SerializableRng.Seed ?? "", game.GameMode.ToString(), game.Ascension,
                    game.Players.Select(p => (p.NetId, p.CharacterId!.Entry))) : null;
                f.Identities.Add(saved);
                f.raw["self_slot"] = self;
                f.raw["network_role"] = net.Type.ToString();
                f.raw["ascension"] = game.Ascension;
                f.raw["saved_run"] = new {
                    same_run = same, act = game.CurrentActIndex + 1, floor = game.VisitedMapCoords.Count,
                    character = me.CharacterId!.Entry, hp = me.CurrentHp, max_hp = me.MaxHp,
                    gold = game.GameMode == GameMode.Blitz ? (int?)null : me.Gold,
                    players = game.Players.Count, connected = saved.PlayerCount, ready = saved.IsPlayerReady(net.NetId)
                };
                if (saved.IsPlayerReady(net.NetId))
                    Button(load.GetNodeOrNull<NClickableControl>("UnreadyButton"), "unready");
                else
                    Button(load.GetNodeOrNull<NClickableControl>("ConfirmButton"), "ready_saved_run");
                break;
        }
        if (f.options.Count > 0) f.reason = "decision_available";
        return f;
    }
}
