using Godot;
using MegaCrit.Sts2.Core.Multiplayer.Game;
using MegaCrit.Sts2.Core.Nodes.GodotExtensions;
using MegaCrit.Sts2.Core.Nodes.Screens.CharacterSelect;
using MegaCrit.Sts2.Core.Nodes.Screens.MainMenu;
using MegaCrit.Sts2.Core.Nodes.Screens.ScreenContext;
using MegaCrit.Sts2.Core.Platform;
using MegaCrit.Sts2.Core.Platform.Steam;

namespace STS2AIAgent.Game;

internal static partial class GameStateService
{
    private static BridgeFrame BuildLobbyFrame()
    {
        var f = new BridgeFrame { reason = "waiting_for_multiplayer_menu" };
        if (GetOpenModal() != null) { f.reason = "manual_modal_required"; return f; }
        var screen = ActiveScreenContext.Instance?.GetCurrentScreen();
        if (screen is not Control root || !root.IsVisibleInTree() || root.IsQueuedForDeletion()) return f;
        f.Identities.Add(root);
        f.raw = new() { ["decision"] = "coop_lobby" };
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
                    if (!string.IsNullOrWhiteSpace(name)) Button(b, "join_friend", new { name });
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
                Button(load.GetNodeOrNull<NClickableControl>("ConfirmButton"), "ready_saved_run");
                Button(load.GetNodeOrNull<NClickableControl>("UnreadyButton"), "unready");
                break;
        }
        if (f.options.Count > 0) f.reason = "decision_available";
        return f;
    }
}
