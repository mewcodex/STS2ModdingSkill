using MegaCrit.Sts2.Core.Nodes.Events.Custom.CrystalSphere;
using System.Reflection;
using System.Text.Json.Serialization;
using MegaCrit.Sts2.Core.CardSelection;
using MegaCrit.Sts2.Core.Combat;
using MegaCrit.Sts2.Core.Commands;
using MegaCrit.Sts2.Core.Context;
using MegaCrit.Sts2.Core.Entities.Cards;
using MegaCrit.Sts2.Core.Entities.Creatures;
using MegaCrit.Sts2.Core.Entities.Players;
using MegaCrit.Sts2.Core.Map;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Models.Potions;
using MegaCrit.Sts2.Core.Rooms;
using MegaCrit.Sts2.Core.Nodes.Cards;
using MegaCrit.Sts2.Core.Nodes.Cards.Holders;
using MegaCrit.Sts2.Core.Nodes.Relics;
using MegaCrit.Sts2.Core.Nodes.Combat;
using MegaCrit.Sts2.Core.Nodes.Rooms;
using MegaCrit.Sts2.Core.Multiplayer.Game;
using MegaCrit.Sts2.Core.Nodes.Screens;
using MegaCrit.Sts2.Core.Nodes.Screens.CardSelection;
using MegaCrit.Sts2.Core.Nodes.Screens.ScreenContext;
using MegaCrit.Sts2.Core.Runs;

namespace STS2AIAgent.Game;

internal sealed record BridgeOption(string id, object command, [property: JsonIgnore] ActionRequest Native);

internal sealed class BridgeFrame
{
    public string screen { get; set; } = "UNKNOWN";
    public string reason { get; set; } = "waiting_for_game";
    public bool navigation { get; set; }
    public Dictionary<string, object?>? raw { get; set; }
    public List<BridgeOption> options { get; } = new();
    // Identity guards are trusted control metadata, NEVER actor features.
    [JsonIgnore] public Sts2ModelPlayer.HandOrder? HandTargetOrder { get; set; }
    [JsonIgnore] public object? RunIdentity { get; set; }
    [JsonIgnore] public object? CombatIdentity { get; set; }
    [JsonIgnore] public bool CounterFlashing { get; set; }
    [JsonIgnore] public List<object> Identities { get; } = new();

    public void Add(string semantic, string native, object? args = null,
        int? option = null, int? card = null, int? target = null, Func<bool>? activate = null)
    {
        options.Add(new($"choice-{options.Count}", new { cmd = "action", action = semantic, args = args ?? new { } },
            new ActionRequest { action = native, option_index = option, card_index = card, target_index = target, Activate = activate }));
    }
}

internal static partial class GameStateService
{
    public static object? BridgeShopExitRoom { get; set; }
    public static bool IsLocalPlayPhase => LocalContext.GetMe(CombatManager.Instance.DebugOnlyGetState())
        ?.PlayerCombatState?.Phase == PlayerTurnPhase.Play;

    internal static NCardBundle[] VisibleBundles(NChooseABundleSelectionScreen screen) =>
        screen.GetNode<Godot.Control>("%BundleRow").GetChildren().OfType<NCardBundle>()
            .Where(bundle => bundle.IsVisibleInTree() && bundle.Hitbox.IsEnabled).ToArray();

    internal static NRelicBasicHolder[] VisibleRelicChoices(NChooseARelicSelection screen) =>
        screen.GetNodeOrNull<Godot.Control>("RelicRow")?.GetChildren().OfType<NRelicBasicHolder>()
            .Where(h => h.IsVisibleInTree() && h.IsEnabled && !h.IsQueuedForDeletion()
                && h.Relic?.Model != null).ToArray() ?? [];

    internal static MegaCrit.Sts2.Core.Nodes.GodotExtensions.NClickableControl? RelicSkip(NChooseARelicSelection screen)
    {
        var button = screen.GetNodeOrNull<MegaCrit.Sts2.Core.Nodes.GodotExtensions.NClickableControl>("SkipButton");
        return button != null && button.IsVisibleInTree() && button.IsEnabled && !button.IsQueuedForDeletion()
            ? button : null;
    }

    private sealed record MapBoss(string? id, int col, int row);

    // Match NMapScreen's two node bindings. Only the current act's rendered map
    // defines the lineup. Never read the encounter queue or infer it from A10.
    private static MapBoss[] VisibleBosses(RunState run)
    {
        if (run.Map is NullActMap) return [];
        var first = run.Map.BossMapPoint.coord;
        var boss = new MapBoss(run.Act.BossEncounter?.Id.Entry, first.col, first.row);
        if (run.Map.SecondBossMapPoint is not { } second) return [boss];
        return [boss, new MapBoss(run.Act.SecondBossEncounter?.Id.Entry, second.coord.col, second.coord.row)];
    }

    // Early overlays can be actionable without a player snapshot. Read the current
    // room on every observation, including when a reward covers and reopens one.
    private static object OverlayContext(RunState run) => new
    {
        act = run.CurrentActIndex + 1,
        floor = run.ActFloor,
        ascension = run.AscensionLevel,
        room_type = run.CurrentRoom?.RoomType.ToString(),
        bosses = VisibleBosses(run)
    };

    // A fresh whitelist, not the upstream agent_view (which includes the run seed).
    public static BridgeFrame BuildBridgeFrame(BridgeCardText? text = null)
    {
        var frame = new BridgeFrame();
        var run = RunManager.Instance.DebugOnlyGetState();
        var screen = ActiveScreenContext.Instance.GetCurrentScreen();
        var combat = CombatManager.Instance.DebugOnlyGetState();
        frame.RunIdentity = run;
        frame.CombatIdentity = CombatManager.Instance.IsInProgress ? combat : null;
        frame.screen = screen switch {
            NChooseARelicSelection => "RELIC_SELECTION",
            NChooseABundleSelectionScreen => "CARD_BUNDLE",
            MegaCrit.Sts2.Core.Nodes.Vfx.NByrdEvolutionVfx => "BYRD_EVOLUTION",
            _ => ResolveScreen(screen)
        };
        if (screen != null) frame.Identities.Add(screen);
        if (run == null) return frame;
        if (RunManager.Instance.NetService.Type != NetGameType.Singleplayer)
        {
            frame.reason = "unsupported_multiplayer_or_replay";
            return frame;
        }
        if (GetOpenModal() is { } modal)
        {
            if (run.CurrentRoom?.RoomType == RoomType.RestSite && !CombatManager.Instance.IsInProgress
                && modal is Godot.Control control && TryRestPicker(frame, control))
            {
                frame.raw!["context"] = OverlayContext(run);
                return frame;
            }
            frame.reason = "manual_modal_required";
            return frame;
        }
        if (frame.screen == "BYRD_EVOLUTION")
        {
            frame.reason = "waiting_for_animation";
            return frame;
        }
        if (screen is NCrystalSphereScreen sphere)
        {
            frame.screen = "SPHERE";
            if (typeof(NCrystalSphereScreen).GetField("_entity", BindingFlags.NonPublic | BindingFlags.Instance)
                ?.GetValue(sphere) is not MegaCrit.Sts2.Core.Events.Custom.CrystalSphereEvent.CrystalSphereMinigame game)
            {
                frame.reason = "waiting_for_sphere";
                return frame;
            }
            frame.raw = new()
            {
                ["context"] = OverlayContext(run),
                ["left"] = game.DivinationCount,
                ["size"] = game.GridSize.ToString(),
                ["tool"] = game.CrystalSphereTool.ToString()
            };
            if (game.IsFinished)
            {
                var button = sphere.GetNode<MegaCrit.Sts2.Core.Nodes.CommonUi.NProceedButton>("%ProceedButton");
                if (button.IsEnabled && button.IsVisibleInTree())
                    frame.Add("finish_sphere", "finish_sphere");
            }
            else
            {
                foreach (var cell in sphere.GetNode<Godot.Control>("%Cells").GetChildren().OfType<NCrystalSphereCell>())
                {
                    if (!cell.Entity.IsHidden || !cell.IsEnabled || !cell.IsVisibleInTree()) continue;
                    int x = cell.Entity.X, y = cell.Entity.Y;
                    frame.Add("scry", "scry", new { x, y }, option: x * 100 + y);
                }
            }
            if (frame.options.Count > 0) frame.reason = "decision_available";
            return frame;
        }
        if (frame.screen is "MAIN_MENU" or "CHARACTER_SELECT" or "UNKNOWN")
        {
            frame.reason = "manual_or_unsupported_screen";
            return frame;
        }
        var player = LocalContext.GetMe(run);
        if (player == null || player.Creature.IsDead || frame.screen == "GAME_OVER")
        {
            frame.reason = "run_finished_or_player_unavailable";
            return frame;
        }
        var pcs = player.PlayerCombatState;
        // Some counters flash on entering rewards, after combat has ended.
        frame.CounterFlashing = player.Relics.Any(CounterFlashing);
        var enemies = combat?.Enemies.Where(e => e.IsAlive).ToList() ?? new List<Creature>();
        var bosses = VisibleBosses(run);
        var onMap = CanChooseMapNode(screen, run);
        var currentBoss = !onMap && run.CurrentRoom is CombatRoom { RoomType: RoomType.Boss } room
            ? room.Encounter.Id.Entry : null;
        var nextBoss = bosses.FirstOrDefault(b => !run.VisitedMapCoords.Contains(new MapCoord(b.col, b.row)));
        var raw = new Dictionary<string, object?>
        {
            ["decision"] = "waiting",
            ["context"] = new {
                act = run.CurrentActIndex + 1, floor = run.ActFloor,
                ascension = run.AscensionLevel, room_type = run.CurrentRoom?.RoomType.ToString(),
                round = combat?.RoundNumber ?? 0, energy = pcs?.Energy ?? 0,
                max_energy = pcs?.MaxEnergy ?? player.MaxEnergy, stars = pcs?.Stars ?? 0,
                bosses,
                current_boss = currentBoss,
                boss = new { id = currentBoss ?? nextBoss?.id },
            },
            ["player"] = new {
                id = player.Character.Id.ToString(), name = player.Character.Id.Entry,
                hp = player.Creature.CurrentHp, max_hp = player.Creature.MaxHp,
                block = player.Creature.Block, gold = player.Gold,
                powers = PublicPowers(player.Creature),
                deck = player.Deck.Cards.Select((c, i) => { text?.Read("d", i, c); return PublicCard(c, i); }).ToArray(),
                deck_size = player.Deck.Cards.Count,
                relics = player.Relics.Select(r => new {
                    id = r.Id.ToString(), name = r.Id.Entry,
                    counter = r.ShowCounter ? (int?)r.DisplayAmount : null,
                    vars = r.DynamicVars.ToDictionary(v => v.Key, v => v.Value.BaseValue),
                }).ToArray(),
                potions = player.PotionSlots.Select((p, i) => (p, i))
                    .Where(t => t.p != null).Select(t => new {
                        id = t.p!.Id.ToString(), name = t.p.Id.Entry, index = t.i,
                        can_use = CanUsePotionAtIndex(screen, combat, run, t.i),
                        target_type = t.p.TargetType.ToString(),
                        vars = t.p.DynamicVars.ToDictionary(v => v.Key, v => v.Value.BaseValue),
                    }).ToArray(),
            },
        };
        text?.ReadTooltips(player);
        text?.ReadPowers(player.Creature, -1);
        // Keep draw composition but canonicalize BEFORE it crosses the HTTP boundary.
        raw["draw_pile_count"] = pcs?.DrawPile.Cards.Count ?? 0;
        raw["draw_pile_public"] = pcs?.DrawPile.Cards.GroupBy(c => c.Id.ToString())
            .OrderBy(g => g.Key, StringComparer.Ordinal)
            .SelectMany(g => Enumerable.Repeat(new { id = g.Key }, g.Count())).ToArray();
        raw["discard_pile"] = pcs?.DiscardPile.Cards.Select((c, i) => PublicCard(c, i)).ToArray();
        raw["exhaust_pile"] = pcs?.ExhaustPile.Cards.Select((c, i) => PublicCard(c, i)).ToArray();
        // Read the same turn/reset state used by the cards, including during a combat choice.
        if (frame.CombatIdentity != null && pcs != null && player.Creature.CombatState != null
            && player.Character is MegaCrit.Sts2.Core.Models.Characters.Fool)
        {
            var melodies = new List<string>(3);
            if (MelodyCmd.HasWahMelody(player)) melodies.Add(nameof(CardTag.Wah));
            if (MelodyCmd.HasChoMelody(player)) melodies.Add(nameof(CardTag.Cho));
            if (MelodyCmd.HasKiMelody(player)) melodies.Add(nameof(CardTag.Ki));
            raw["fool"] = new {
                available_arrows = pcs.AvailableArrowCount, arrow_slots = pcs.Arrows.Count,
                melodies, melody_count = melodies.Count
            };
        }
        frame.raw = raw;
        // A results overlay (e.g. Pandora's Box) blocks the room underneath.
        // Never offer room actions or treat the displayed cards as selectable.
        if (frame.screen == "CARDS_VIEW")
        {
            raw["decision"] = "cards_view";
            if (GetCardsViewCloseButton(screen) is not { } closeButton)
            {
                frame.reason = "waiting_for_cards_view_close";
                return frame;
            }
            if (screen is NSimpleCardsViewScreen results &&
                results.GetNodeOrNull<NCardGrid>("CardGrid") is { } grid && grid.IsVisibleInTree())
                raw["cards"] = grid.CurrentlyDisplayedCards.Select((c, i) => { text?.Read("c", i, c); return PublicCard(c, i); }).ToArray();
            frame.Identities.Add(closeButton);
            frame.Add("close_cards_view", "close_cards_view");
            frame.reason = "decision_available";
            return frame;
        }
        if (screen is NChooseARelicSelection relicScreen)
        {
            raw["decision"] = "relic_selection";
            var holders = VisibleRelicChoices(relicScreen);
            raw["options"] = holders.Select((holder, index) => {
                var model = holder.Relic.Model!;
                var id = model.Id.ToString();
                string title = id, description = "";
                try {
                    var tip = model.HoverTip;
                    title = tip.Title ?? id;
                    description = tip.Description ?? "";
                }
                catch (Exception) { /* Preserve the visible choice even if a custom tooltip fails. */ }
                frame.Identities.Add(holder);
                frame.Identities.Add(model);
                frame.Add("choose_relic", "choose_relic", new { option_index = index }, option: index);
                return new { index, id, title, description };
            }).ToArray();
            if (holders.Length > 0 && RelicSkip(relicScreen) is { } skip)
            {
                frame.Identities.Add(skip);
                frame.Add("skip_relic", "skip_relic");
            }
            frame.reason = frame.options.Count > 0 ? "decision_available" : "waiting_for_relic_choices";
            return frame;
        }
        if (screen is NChooseABundleSelectionScreen bundleScreen)
        {
            raw["decision"] = "card_bundle";
            var bundles = VisibleBundles(bundleScreen);
            // Card numbers are local to this view. A preview moves the actual
            // card nodes into a different, visible row and hides all bundles.
            var slot = 0;
            var small = bundles.Sum(b => b.Bundle.Count) <= 6;
            raw["bundles"] = bundles.Select((bundle, i) => new
            {
                index = i,
                cards = bundle.Bundle.Select((card, cardIndex) => {
                    text?.Read("c", slot++, card, reward: small, displayNode: bundle.CardNodes.ElementAtOrDefault(cardIndex));
                    return PublicCard(card, cardIndex);
                }).ToArray(),
            }).ToArray();
            if (bundles.Length == 0 &&
                bundleScreen.GetNodeOrNull<Godot.Control>("%BundlePreviewContainer") is { } preview &&
                preview.IsVisibleInTree() && bundleScreen.GetNodeOrNull<Godot.Control>("%Cards") is { } holders &&
                preview.IsAncestorOf(holders))
            {
                var visible = holders.GetChildren().OfType<NPreviewCardHolder>()
                    .Where(h => h.IsVisibleInTree() && !h.IsQueuedForDeletion() &&
                        h.CardNode is { Visibility: MegaCrit.Sts2.Core.Entities.UI.ModelVisibility.Visible } node &&
                        node.IsVisibleInTree() && h.CardModel != null).ToArray();
                raw["bundle_preview"] = visible.Select((h, i) => {
                    text?.Read("c", i, h.CardModel!, h, reward: visible.Length <= 6);
                    return PublicCard(h.CardModel!, i);
                }).ToArray();
            }
            for (int i = 0; i < bundles.Length; i++)
            {
                frame.Identities.Add(bundles[i]);
                frame.Add("preview_bundle", "preview_bundle", new { bundle_index = i }, option: i);
            }
            foreach (var (action, path) in new[] {
                ("confirm_bundle", "%Confirm"), ("cancel_bundle", "%Cancel"), ("skip_bundle", "%SkipButton"),
            })
            {
                var button = bundleScreen.GetNode<MegaCrit.Sts2.Core.Nodes.GodotExtensions.NClickableControl>(path);
                if (button.IsVisibleInTree() && button.IsEnabled)
                    frame.Add(action, action);
            }
            frame.reason = frame.options.Count > 0 ? "decision_available" : "waiting_for_card_bundle";
            return frame;
        }
        if (NTargetManager.Instance is { IsInSelection: true } targeting)
        {
            frame.screen = "TARGET_SELECTION";
            raw["decision"] = "choose_target";
            var targets = BridgeTargetCandidates(targeting, enemies);
            raw["enemies"] = targets.Select(n => new {
                id = n.Entity.ModelId.ToString(), hp = n.Entity.CurrentHp, block = n.Entity.Block,
                combat_index = CombatIndex(enemies, n),
            }).ToArray();
            for (int i = 0; i < targets.Length; i++)
            {
                frame.Identities.Add(targets[i]);
                frame.Add("choose_target", "bridge_choose_target", new { target_index = i }, option: i);
            }
            frame.Add("cancel_target", "bridge_cancel_target");
            if (BridgeTargetConfirm() is { } confirm)
            {
                raw["can_confirm"] = true;
                frame.Identities.Add(confirm);
                frame.Add("confirm_target", "bridge_confirm_target");
            }
            frame.reason = "decision_available";
            return frame;
        }

        void AddPublicEnemies()
        {
            raw["enemies"] = enemies.Select((e, i) => new {
                instance_id = $"enemy:{i}", id = e.ModelId.ToString(), hp = e.CurrentHp,
                max_hp = e.MaxHp, block = e.Block, is_hittable = e.IsHittable,
                powers = PublicPowers(e),
                intents = (HidesIntent(e) || HidesIntent(player.Creature)
                    ? new[] { new { type = "未知", damage = (int?)null, hits = (int?)null } }
                    : BuildEnemyIntentPayloads(e).Select(intent => new {
                    type = intent.intent_type, damage = intent.total_damage, hits = intent.hits,
                }).ToArray()),
            }).ToArray();
        }

        var isSelectionScreen = screen is NCardGridSelectionScreen or NChooseACardSelectionScreen
            || TryGetCombatHandSelection(screen, out _);
        var selected = isSelectionScreen ? BuildSelectionPayload(screen) : null;
        if (frame.screen == "CARD_SELECTION" && !isSelectionScreen && screen is not NCardRewardSelectionScreen)
        {
            frame.reason = "unsupported_selector";
            return frame;
        }
        if (selected != null)
        {
            var grid = screen as NCardGridSelectionScreen;
            var prefs = grid == null ? null : BridgeGridPrefs(grid);
            if (TryGetCombatHandSelection(screen, out var selectingHand))
                prefs = TryGetCombatHandSelectionPrefs(selectingHand!);
            var minimum = prefs?.MinSelect ?? (selected.kind.StartsWith("combat_hand") ? selected.min_select : 1);
            var maximum = prefs?.MaxSelect ?? (selected.kind.StartsWith("combat_hand") ? selected.max_select : 1);
            var chosen = grid == null ? null : BridgeDeckSelectedCards(grid);
            var selectedCount = chosen?.Count ?? selected.selected_count;
            var handSelection = selected.kind.StartsWith("combat_hand");
            var flexibleGrid = grid is NSimpleCardSelectScreen or NCombatPileCardSelectScreen
                or NDeckEnchantSelectScreen or NDeckTransformSelectScreen or NDeckCardSelectScreen;
            if ((minimum != 1 || maximum != 1 || selectedCount != 0) && !handSelection &&
                (chosen == null || (minimum != maximum && !flexibleGrid)))
            {
                frame.reason = "unsupported_multi_card_or_pending_selection";
                return frame;
            }
            var canConfirm = handSelection ? CanConfirmSelection(screen) :
                flexibleGrid && BridgeGridCanConfirm(grid!);
            if (canConfirm)
                frame.Add("confirm_selection", "confirm_selection");
            var canSkip = canConfirm && selectedCount == 0 && minimum == 0;
            var choices = GetDeckSelectionOptions(screen);
            var customRows = grid is NSimpleCardSelectScreen && choices.Any(c => c.Holder != null);
            // A generic combat grid may reuse a prompt from another effect.
            // Derive the source only from the visible candidates, never the draw order.
            var fromDiscard = CombatManager.Instance.IsInProgress && grid is NSimpleCardSelectScreen
                && !customRows && choices.Count > 0 && choices.All(c => c.Card.Pile?.Type == PileType.Discard);
            if (chosen != null)
                raw["selected_indices"] = Enumerable.Range(0, choices.Count)
                    .Where(i => chosen.Contains(choices[i].Card)).ToArray();
            raw["can_confirm"] = canConfirm;
            raw["decision"] = "card_select";
            raw["cards"] = choices.Select((choice, i) => {
                text?.Read("c", i, choice.Card, choice.Holder);
                var item = PublicCard(choice.Card, i);
                if (customRows) item["source_zone"] = choice.Card.Pile?.Type.ToString() ?? "Unknown";
                return item;
            }).ToArray();
            raw["min_select"] = minimum;
            raw["max_select"] = maximum;
            raw["selected_count"] = selectedCount;
            raw["can_skip"] = canSkip;
            // Only the visible candidates, never the rest of a filtered hand.
            var activePicker = CombatManager.Instance.IsInProgress && combat != null && pcs != null;
            var wholeHand = activePicker && handSelection && !customRows && choices.Count > 0
                && choices.Count == pcs!.Hand.Cards.Count
                && choices.Select((c, i) => ReferenceEquals(c.Card, pcs.Hand.Cards[i])).All(x => x);
            if (activePicker)
            {
                AddPublicEnemies();
                frame.Identities.AddRange(enemies);
                if (text != null)
                    for (var i = 0; i < enemies.Count; i++) text.ReadPowers(enemies[i], i);
                if (!string.IsNullOrWhiteSpace(selected.prompt)) raw["picker_prompt"] = selected.prompt;
                if (wholeHand && minimum == 1 && maximum == 1 && selectedCount == 0)
                    frame.HandTargetOrder = new(pcs!.Hand.Cards.Cast<object>().ToArray(), enemies.Cast<object>().ToArray());
            }
            raw["selection_context"] = new {
                complete_hand = wholeHand,
                purpose = prefs?.Prompt?.LocEntryKey switch {
                    "TO_UPGRADE" => "upgrade", "TO_TRANSFORM" => "transform", "TO_ENCHANT" => "enchant",
                    "TO_REMOVE" => "remove", "TO_DISCARD" => "discard", "TO_EXHAUST" => "exhaust",
                    _ => selected.kind.Contains("upgrade") ? "upgrade" : selected.kind.Contains("transform") ? "transform" :
                        selected.kind.Contains("enchant") ? "enchant" : CombatManager.Instance.IsInProgress ? "combat_choice" : "unknown",
                },
                source_zone = customRows ? "rows" : fromDiscard ? "discard" : selected.kind.StartsWith("combat_hand") ? "hand" :
                    selected.kind.StartsWith("deck_") ? "deck" : "unknown",
                source_id = "unknown", min_select = minimum, max_select = maximum,
                can_skip = canSkip, in_combat = CombatManager.Instance.IsInProgress, provenance = "gui_selector",
            };
            for (var i = 0; i < choices.Count; i++)
            {
                frame.Identities.Add(choices[i].Card);
                if (customRows && choices[i].Holder is { } holder) frame.Identities.Add(holder);
                if (chosen == null || (selectedCount < maximum && !chosen.Contains(choices[i].Card)))
                    frame.Add("select_cards", "select_deck_card", new { indices = i.ToString() }, option: i);
            }
        }
        else if (combat != null && EffectChoices() is { Length: > 0 } effects)
        {
            frame.screen = "EFFECT_CHOICE";
            raw["decision"] = "effect_choice";
            foreach (var (button, label) in effects)
            {
                frame.Identities.Add(button);
                frame.Add("choose_effect", "choose_effect", new { index = frame.options.Count, text = label },
                    activate: () =>
                    {
                        if (!effects.SequenceEqual(EffectChoices())) return false;
                        button.EmitSignal(Godot.BaseButton.SignalName.Pressed);
                        return true;
                    });
            }
        }
        else if (CanEndTurn(screen, combat))
        {
            if (RunManager.Instance.ActionExecutor.CurrentlyRunningAction != null)
            {
                frame.reason = "waiting_for_action_queue";
                return frame;
            }
            raw["decision"] = "combat_play";
            if (text != null)
                for (var i = 0; i < enemies.Count; i++) text.ReadPowers(enemies[i], i);
            var queue = pcs!.OrbQueue;
            raw["orb_capacity"] = queue.Capacity;
            raw["orbs"] = queue.Orbs.Select((orb, i) => BuildCombatOrbPayload(orb, i)).ToArray();
            raw["pets"] = pcs.Pets.Where(p => p.IsAlive && p.Monster is MegaCrit.Sts2.Core.Models.Monsters.Osty).Select(p => new {
                id = p.ModelId.ToString(), hp = p.CurrentHp, max_hp = p.MaxHp,
                block = p.Block, powers = PublicPowers(p),
            }).ToArray();
            AddPublicCommands(raw, player);
            raw["hand"] = pcs!.Hand.Cards.Select((c, i) => { text?.Read("h", i, c); return PublicCard(c, i, enemies); }).ToArray();
            AddPublicEnemies();
            frame.HandTargetOrder = new(pcs.Hand.Cards.Cast<object>().ToArray(), enemies.Cast<object>().ToArray());
            frame.Identities.AddRange(pcs.Hand.Cards);
            frame.Identities.AddRange(enemies);
            for (var i = 0; i < pcs.Hand.Cards.Count; i++)
            {
                var c = pcs.Hand.Cards[i];
                if (!c.CanPlay(out _, out _) || !IsCardTargetSupported(c)) continue;
                if (c.TargetType == TargetType.AnyEnemy || HasCustomTarget(c))
                {
                    var nativeTargets = GetCardTargetIndices(combat!, c);
                    if (nativeTargets.Contains(-1))
                        frame.Add("play_card", "play_card", new { card_index = i, target_index = -1 }, card: i, target: -1);
                    for (var j = 0; j < enemies.Count; j++)
                    {
                        var nativeIndex = combat!.Enemies.ToList().IndexOf(enemies[j]);
                        if (nativeTargets.Contains(nativeIndex))
                            frame.Add("play_card", "play_card", new { card_index = i, target_index = j }, card: i, target: nativeIndex);
                    }
                }
                else if (!CardRequiresTarget(c))
                    frame.Add("play_card", "play_card", new { card_index = i }, card: i);
            }
            foreach (var (potion, i) in player.PotionSlots.Select((p, i) => (p, i)))
            {
                if (potion == null || !CanUsePotionAtIndex(screen, combat, run, i)) continue;
                if (potion.TargetType == TargetType.AnyEnemy)
                {
                    for (var j = 0; j < enemies.Count; j++)
                        if (enemies[j].IsHittable)
                            frame.Add("use_potion", "use_potion", new { potion_index = i, target_index = j },
                                option: i, target: combat!.Enemies.ToList().IndexOf(enemies[j]));
                }
                else if (!PotionRequiresTarget(combat, potion))
                    frame.Add("use_potion", "use_potion", new { potion_index = i }, option: i);
            }
            Sts2ModelPlayer.CombatPanels.Capture(frame, player, enemies);
            frame.Add("end_turn", "end_turn");
        }
        else if (CanChooseRewardCard(screen) || screen is NCardRewardSelectionScreen)
        {
            raw["decision"] = "card_reward";
            var cards = GetCardRewardOptions(screen);
            raw["cards"] = cards.Select((h, i) => {
                text?.Read("c", i, h.CardModel!, h, reward: cards.Count <= 5);
                return PublicCard(h.CardModel!, i);
            }).ToArray();
            raw["can_skip"] = CanSkipRewardCards(screen);
            for (var i = 0; i < cards.Count; i++)
            {
                frame.Identities.Add(cards[i].CardModel!);
                frame.Add("select_card_reward", "choose_reward_card", new { card_index = i }, option: i);
            }
            var alternatives = GetCardRewardAlternativeButtons(screen);
            raw["alternatives"] = alternatives.Select(BuildRewardAlternativePayload).ToArray();
            for (var i = 0; i < alternatives.Count; i++)
            {
                var button = alternatives[i];
                frame.Identities.Add(button);
                if (IsRewardSkip(button))
                    frame.Add("skip_card_reward", "skip_reward_cards", option: i);
                else
                    frame.Add("choose_reward_alternative", "choose_reward_alternative",
                        new { alternative_index = i, label = GetButtonLabel(button) }, option: i);
            }
        }
        else if (onMap)
        {
            var map = BuildMapPayload(screen, run)!;
            raw["decision"] = "map_select";
            raw["choices"] = map.available_nodes.Select(n => new { col = n.col, row = n.row, type = n.node_type, marked = n.marked }).ToArray();
            raw["map"] = new {
                current_coord = map.current_node,
                bosses,
                rows = map.nodes.GroupBy(n => n.row).OrderBy(g => g.Key).Select(g => g.Select(n => new {
                    col = n.col, row = n.row, type = n.node_type,
                    children = n.children, visited = n.visited, current = n.is_current, marked = n.marked,
                }).ToArray()).ToArray(),
                boss = map.nodes.Where(n => n.is_boss).Select(n => new { col = n.col, row = n.row, type = n.node_type }).FirstOrDefault(),
                second_boss = map.nodes.Where(n => n.is_second_boss).Select(n => new { col = n.col, row = n.row, type = n.node_type }).FirstOrDefault(),
            };
            foreach (var n in map.available_nodes)
                frame.Add("select_map_node", "choose_map_node", new { col = n.col, row = n.row }, option: n.index);
        }
        else if (CanChooseEventOption(screen))
        {
            var evt = BuildEventPayload(screen)!;
            raw["decision"] = "event_choice";
            raw["event_name"] = evt.event_id;
            raw["event_finished"] = evt.is_finished;
            var body = BridgeEventText(screen as NEventRoom, evt.description);
            if (!string.IsNullOrWhiteSpace(body)) raw["event_text"] = body;
            raw["options"] = evt.options;
            foreach (var o in evt.options.Where(o => !o.is_locked))
                if (!(o.text_key.Contains("TEZCATARA", StringComparison.OrdinalIgnoreCase)
                    && o.text_key.Contains("STORYBOOK", StringComparison.OrdinalIgnoreCase)))
                    frame.Add("choose_option", "choose_event_option", new { option_index = o.index }, option: o.index);
        }
        else if (CanChooseRestOption(screen))
        {
            var rest = BuildRestPayload(screen)!;
            raw["decision"] = "rest_site";
            raw["options"] = rest.options;
            foreach (var o in rest.options.Where(o => o.is_enabled))
                frame.Add("choose_option", "choose_rest_option", new { option_index = o.index }, option: o.index);
            // Optional repeat purchases can coexist with an enabled, visible exit.
            if (CanProceed(screen)) frame.Add("ui_proceed", "proceed");
        }
        else if (GetMerchantInventoryScreen(screen)?.IsOpen == true)
        {
            var shop = BuildShopPayload(screen, includeCards: false)!;
            text?.ReadTooltips(player, screen);
            raw["decision"] = "shop";
            // Read each public card once. The old intermediate shop descriptor
            // formatted its unbound Description and then discarded the result.
            var entries = GetMerchantCardEntries(screen);
            raw["cards"] = entries.Select((entry, index) => {
                var card = entry.CreationResult?.Card;
                if (entry.IsStocked && card != null) text?.Read("c", index, card);
                var row = card != null ? PublicCard(card, index)
                    : new Dictionary<string, object?> { ["id"] = string.Empty, ["index"] = index };
                row["card_cost"] = row.GetValueOrDefault("cost");
                row["cost"] = entry.IsStocked ? entry.Cost : 0;
                row["is_stocked"] = entry.IsStocked;
                row["on_sale"] = entry.IsOnSale;
                return row;
            }).ToArray();
            raw["relics"] = shop.relics.Select(r => new { index = r.index, id = "RELIC." + r.relic_id, cost = r.price, is_stocked = r.is_stocked }).ToArray();
            raw["potions"] = shop.potions.Select(p => new { index = p.index, id = "POTION." + p.potion_id, cost = p.price, is_stocked = p.is_stocked }).ToArray();
            raw["card_removal_cost"] = shop.card_removal?.available == true && !shop.card_removal.used ? (int?)shop.card_removal.price : null;
            for (int i = 0; i < entries.Count; i++)
                if (entries[i].IsStocked && entries[i].EnoughGold)
                    frame.Add("buy_card", "buy_card", new { card_index = i }, option: i);
            foreach (var r in shop.relics.Where(r => r.is_stocked && r.enough_gold))
                frame.Add("buy_relic", "buy_relic", new { relic_index = r.index }, option: r.index);
            if (player.PotionSlots.Any(p => p == null))
            {
                foreach (var p in shop.potions.Where(p => p.is_stocked && p.enough_gold))
                    frame.Add("buy_potion", "buy_potion", new { potion_index = p.index }, option: p.index);
            }
            // The shop payload's enough_gold also requires a free slot. Check
            // stock and price on the merchant entry before offering a discard.
            else if (GetMerchantPotionEntries(screen).Any(p => p.IsStocked && p.EnoughGold))
            {
                raw["shop_potions_full"] = true;
                AddPotionDiscards(frame, run, player);
            }
            if (shop.card_removal?.available == true && !shop.card_removal.used && shop.card_removal.enough_gold)
                frame.Add("remove_card", "remove_card_at_shop");
            if (CanCloseShopInventory(screen)) frame.Add("leave_room", "close_shop_inventory");
        }
        else
        {
            frame.navigation = true;
            var rewards = BuildRewardPayload(screen);
            var chest = BuildChestPayload(screen);
            var fullPotionSlots = player.PotionSlots.All(p => p != null);
            var blockedPotion = fullPotionSlots ? rewards?.rewards.FirstOrDefault(r => r.reward_type == "Potion") : null;
            if (blockedPotion != null)
                raw["blocked_potion"] = blockedPotion.description;
            // Reward groups share a room. Keep the native button identity and index
            // even when another reward disappears or a skipped group stays visible.
            if (rewards?.rewards.Length > 0)
            {
                var buttons = GetRewardButtons(screen);
                raw["rewards"] = rewards.rewards;
                foreach (var reward in rewards.rewards)
                {
                    var button = buttons[reward.index];
                    frame.Identities.Add(button);
                    if (button.Reward != null) frame.Identities.Add(button.Reward);
                    if (!reward.claimable || (fullPotionSlots && reward.reward_type == "Potion")) continue;
                    raw.TryAdd("navigation_reward_type", reward.reward_type);
                    frame.Add("ui_claim_reward", "claim_reward", new { reward_index = reward.index }, option: reward.index);
                }
                if (rewards.can_proceed)
                    frame.Add("ui_proceed_rewards", "leave_pending_rewards");
                if (blockedPotion != null)
                    AddPotionDiscards(frame, run, player);
                if (frame.options.Count == 0) frame.reason = "manual_unclaimable_reward";
            }
            else if (rewards?.can_proceed == true && CanCollectRewardsAndProceed(screen))
                frame.Add("ui_proceed_rewards", "proceed_rewards_only");
            else if (CanOpenChest(screen)) frame.Add("ui_open_chest", "open_chest");
            else if (chest?.relic_options.Length == 1 && CanChooseTreasureRelic(screen))
                frame.Add("ui_claim_chest_relic", "choose_treasure_relic", option: chest.relic_options[0].index);
            else if (chest?.relic_options.Length > 1 && !chest.has_relic_been_claimed)
                frame.reason = "unsupported_relic_choice";
            else if (CanOpenShopInventory(screen) && !ReferenceEquals(BridgeShopExitRoom, run.CurrentRoom))
            {
                frame.Add("ui_open_shop", "open_shop_inventory");
                if (screen is MegaCrit.Sts2.Core.Nodes.Events.Custom.NFakeMerchant && CanProceed(screen))
                    frame.Add("ui_proceed", "proceed");
            }
            else if (CanProceed(screen)) frame.Add("ui_proceed", "proceed");
            // Preserve the existing navigation index. Only offer native, non-targeted
            // potions on an actionable reward screen, never on a modal or while waiting.
            if (rewards != null && frame.options.Count > 0 && !CombatManager.Instance.IsInProgress)
                foreach (var (potion, i) in player.PotionSlots.Select((p, i) => (p, i)))
                    if (potion != null && potion.TargetType != TargetType.TargetedNoCreature
                        && CanUsePotionAtIndex(screen, combat, run, i)
                        && !PotionRequiresTarget(combat, potion))
                        frame.Add("use_potion", "use_potion", new { potion_index = i }, option: i);
            raw["decision"] = "navigation";
        }
        OfferMerchantActions(frame, screen, run, combat, player);
        if (frame.options.Count > 0) frame.reason = "decision_available";
        else if (frame.reason == "waiting_for_game") frame.reason = "waiting_or_unsupported_screen";
        return frame;
    }

    // No creature is selected for the out-of-combat throw. A shop overlay, a hidden
    // event merchant or a just-started fight cannot serve as the previous target.
    private static MegaCrit.Sts2.Core.Nodes.Rooms.NMerchantButton? MerchantTarget(
        IScreenContext? screen, RunState run)
    {
        if (CombatManager.Instance.IsInProgress
            || run.CurrentRoom is not { } room || screen is not (NMerchantRoom or MegaCrit.Sts2.Core.Nodes.Events.Custom.NFakeMerchant))
            return null;
        var (button, context) = MegaCrit.Sts2.Core.Models.Potions.FoulPotion.GetFoulPotionMerchantTarget(room);
        return ReferenceEquals(context, screen) && Godot.GodotObject.IsInstanceValid(button)
            && button is { IsEnabled: true, IsLocalPlayerDead: false } && button.IsVisibleInTree()
            && !button.IsQueuedForDeletion() ? button : null;
    }

    private static void OfferMerchantActions(BridgeFrame frame, IScreenContext? screen,
        RunState run, CombatState? combat, MegaCrit.Sts2.Core.Entities.Players.Player player)
    {
        if (screen is not (NMerchantRoom or MegaCrit.Sts2.Core.Nodes.Events.Custom.NFakeMerchant)) return;
        // The potion can already be out of the queue while a dialogue plays.
        // The fake merchant disables its button first and sets StartedFight afterwards.
        if (CombatManager.Instance.IsInProgress
            || (screen is MegaCrit.Sts2.Core.Nodes.Events.Custom.NFakeMerchant fake &&
                (fake.MerchantButton is not { IsEnabled: true } ||
                 run.CurrentRoom is MegaCrit.Sts2.Core.Rooms.EventRoom {
                    LocalMutableEvent: MegaCrit.Sts2.Core.Models.Events.FakeMerchant { StartedFight: true } }))
            || RunManager.Instance.ActionExecutor.CurrentlyRunningAction is MegaCrit.Sts2.Core.GameActions.UsePotionAction
            || player.PotionSlots.Any(p => p is MegaCrit.Sts2.Core.Models.Potions.FoulPotion { IsQueued: true }))
        {
            frame.options.Clear();
            frame.reason = "waiting_for_action_queue";
            return;
        }
        if (frame.options.Count == 0 || MerchantTarget(screen, run) is not { } button) return;
        var kind = screen is NMerchantRoom ? "real" : "fake";
        frame.Identities.Add(button);
        for (int i = 0; i < player.PotionSlots.Count; ++i)
        {
            if (player.PotionSlots[i] is not MegaCrit.Sts2.Core.Models.Potions.FoulPotion potion
                || potion.TargetType != TargetType.TargetedNoCreature || !CanUsePotionAtIndex(screen, combat, run, i))
                continue;
            frame.Identities.Add(potion);
            frame.Add("throw_at_merchant", "use_potion", new { potion_index = i, merchant = kind }, option: i);
        }
        if (ReferenceEquals(BridgeShopExitRoom, run.CurrentRoom) && CanOpenShopInventory(screen)
            && frame.options.Any(o => o.Native.action == "proceed"))
            frame.Add("ui_open_shop", "open_shop_inventory");
    }

    private static void AddPotionDiscards(BridgeFrame frame, RunState run, Player player)
    {
        for (int i = 0; i < player.PotionSlots.Count; ++i)
            if (CanDiscardPotionAtIndex(run, i))
                frame.Add("discard_potion", "discard_potion", new { potion_index = i }, option: i);
    }

    private static int? CombatIndex(List<Creature> enemies, NCreature node)
    {
        var index = enemies.IndexOf(node.Entity);
        return index >= 0 ? index : null;
    }

    private static string? BridgeEventText(NEventRoom? room, string? description)
    {
        if (!string.IsNullOrWhiteSpace(description)
            && !description.EndsWith(".description", StringComparison.OrdinalIgnoreCase))
            return description;
        // Ancient dialogue is separate from the normal description. All lines are
        // created up front, so never read a transparent or unrevealed line.
        try
        {
            if (room?.Layout is not { } layout || !layout.IsVisibleInTree()) return null;
            var body = layout.GetNodeOrNull<Godot.RichTextLabel>("%EventDescription");
            if (body != null && body.IsVisibleInTree() && body.Modulate.A > 0
                && !string.IsNullOrWhiteSpace(body.Text)
                && !body.Text.EndsWith(".description", StringComparison.OrdinalIgnoreCase))
                return body.Text;
            if (layout is not MegaCrit.Sts2.Core.Nodes.Events.NAncientEventLayout
                || layout.GetNodeOrNull<Godot.VBoxContainer>("%DialogueContainer") is not { } lines)
                return null;
            for (var i = lines.GetChildCount() - 1; i >= 0; i--)
            {
                if (lines.GetChild(i) is not MegaCrit.Sts2.Core.Nodes.Events.NAncientDialogueLine line
                    || !line.IsVisibleInTree() || line.Modulate.A <= 0) continue;
                var label = line.GetNodeOrNull<Godot.RichTextLabel>("%Text");
                if (label != null && label.IsVisibleInTree() && label.Modulate.A > 0
                    && !string.IsNullOrWhiteSpace(label.Text)) return label.Text;
            }
        }
        catch (Exception) { /* Event layout detached during a transition. */ }
        return null;
    }

    // Some targeting overlays reuse the hand's native confirmation button.
    // Never infer confirmation from the number of clicks or from a hovered node.
    internal static MegaCrit.Sts2.Core.Nodes.CommonUi.NConfirmButton? BridgeTargetConfirm()
    {
        if (NTargetManager.Instance?.IsInSelection != true
            || NCombatRoom.Instance?.Ui?.Hand is not { IsInCardSelection: false } hand
            || !TryGetCombatHandConfirmButton(hand, out var button)
            || button is not { IsEnabled: true } || !button.IsVisibleInTree())
            return null;
        return button;
    }

    internal static NCreature[] BridgeTargetCandidates(NTargetManager picker, List<Creature>? enemies = null)
    {
        // Scene nodes can be in spawn order. Use live combat order for both
        // rendering and execution, retaining picker-only candidates at the end.
        enemies ??= CombatManager.Instance.DebugOnlyGetState()?.Enemies.Where(e => e.IsAlive).ToList() ?? [];
        return NCombatRoom.Instance?.CreatureNodes
            .Where(n => n.IsVisibleInTree() && n.Entity.IsHittable && picker.AllowedToTargetNode(n))
            .OrderBy(n => CombatIndex(enemies, n) ?? int.MaxValue)
            .ToArray() ?? [];
    }

    private static CardSelectorPrefs? BridgeGridPrefs(NCardGridSelectionScreen screen) =>
        screen.GetType().GetField("_prefs", BindingFlags.Instance | BindingFlags.NonPublic)
            ?.GetValue(screen) as CardSelectorPrefs?;

    private static HashSet<CardModel>? BridgeDeckSelectedCards(NCardGridSelectionScreen screen) =>
        screen is NSimpleCardSelectScreen or NCombatPileCardSelectScreen or NDeckCardSelectScreen
            or NDeckTransformSelectScreen or NDeckEnchantSelectScreen or NDeckUpgradeSelectScreen
        ? screen.GetType().GetField("_selectedCards", BindingFlags.Instance | BindingFlags.NonPublic)
            ?.GetValue(screen) as HashSet<CardModel>
        : null;

    internal static bool BridgeGridCanConfirm(NCardGridSelectionScreen screen) =>
        screen is NDeckEnchantSelectScreen or NDeckTransformSelectScreen
            ? screen.GetNodeOrNull<MegaCrit.Sts2.Core.Nodes.CommonUi.NConfirmButton>("Confirm") is { IsEnabled: true, Visible: true }
            : screen is (NSimpleCardSelectScreen or NCombatPileCardSelectScreen or NDeckCardSelectScreen)
        && screen.GetNodeOrNull<MegaCrit.Sts2.Core.Nodes.CommonUi.NConfirmButton>("%Confirm") is { IsEnabled: true };

    // Inspect the native set after the click. An enabled Confirm means "may stop",
    // not "must stop": e.g. a 0..3 picker already enables it with zero selected.
    internal static bool BridgeDeckSelectionIsPartial(NCardGridSelectionScreen screen) =>
        Godot.GodotObject.IsInstanceValid(screen) && screen.IsInsideTree()
        && BridgeGridPrefs(screen) is { MaxSelect: > 1 } prefs
        && BridgeDeckSelectedCards(screen) is { } cards && cards.Count < prefs.MaxSelect;

    // Several base game counters briefly display the trigger threshold while
    // flashing. Only inspect the animation flag, never the underlying count.
    private static readonly Dictionary<Type, FieldInfo?> FlashFlags = new();
    private static bool CounterFlashing(RelicModel relic)
    {
        var type = relic.GetType();
        if (type.Assembly != typeof(RelicModel).Assembly || !relic.ShowCounter) return false;
        if (!FlashFlags.TryGetValue(type, out var flag))
        {
            flag = type.GetField("_isActivating", BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.DeclaredOnly);
            FlashFlags[type] = flag;
        }
        return flag?.FieldType == typeof(bool) && flag.GetValue(relic) is true;
    }

    private static bool HidesIntent(Creature c) => c.Powers.Any(p =>
        p.Id.Entry.Contains("HIDDEN_INTENT") || p.Id.Entry.Contains("HIDE_INTENT") ||
        p.Id.Entry.Contains("INTENT_HIDDEN"));

    // A mod can compute icon text from turn counters unrelated to Amount.
    private static int? VisibleAmount(PowerModel power)
    {
        try { return power.DisplayAmount; }
        catch { return null; }
    }

    private static object[] PublicPowers(Creature creature) => creature.Powers.Select(p => (object)new {
        id = p.Id.ToString(), name = p.Id.Entry, amount = p.Amount, visible_amount = VisibleAmount(p),
    }).ToArray();

    // Optional public pile. Only read the display list, never invoke a selection or RNG helper.
    private static void AddPublicCommands(Dictionary<string, object?> raw, Player player)
    {
        var api = player.Character.GetType().Assembly.GetType("TheTide.Scripts.hook.CustomSelectCmd");
        if (api == null) return;
        try
        {
            var read = api.GetMethod("Commands", BindingFlags.Public | BindingFlags.Static, [typeof(Player)]);
            if (read?.Invoke(null, [player]) is IEnumerable<CardModel> cards)
            {
                raw["commands"] = cards.Select((card, i) => PublicCard(card, i)).ToArray();
                return;
            }
        }
        catch (Exception) { /* Incompatible optional mod. Keep the rest of the observation. */ }
        raw["commands_unavailable"] = true;
    }

    private static Dictionary<string, object?> PublicCard(CardModel card, int index, List<Creature>? targets = null)
    {
        var result = new Dictionary<string, object?> {
            ["id"] = card.Id.ToString(), ["index"] = index, ["name"] = card.Title,
            ["costs_x"] = card.EnergyCost.CostsX, ["star_costs_x"] = card.HasStarCostX,
            ["cost"] = card.EnergyCost.GetResolved(), ["star_cost"] = Math.Max(0, card.GetStarCostWithModifiers()),
            ["type"] = card.Type.ToString(), ["rarity"] = card.Rarity.ToString(),
            ["target_type"] = card.TargetType.ToString(), ["upgraded"] = card.IsUpgraded,
            ["keywords"] = card.Keywords.Where(k => k != CardKeyword.None).Select(k => k.ToString()).ToArray(),
            ["stats"] = card.DynamicVars.ToDictionary(v => v.Key.ToLowerInvariant(), v => v.Value.BaseValue),
            ["can_play"] = targets != null && card.CanPlay(out _, out _) && IsCardTargetSupported(card),
            ["runtime_specs"] = Sts2ModelPlayer.RuntimeEffectProjection.Build(card),
        };
        try { result["description"] = card.Description.GetRawText(); }
        catch { result["description"] = ""; }
        // The shared token's localization is empty. Its public pile text includes the
        // effects of this specific instance, including multiple effects on one token.
        if (card.Id.Entry == "THE_TIDE_CARD_COMMAND_CARD")
        {
            try { result["description"] = card.GetDescriptionForPile(card.Pile?.Type ?? PileType.None); }
            catch (Exception) { /* Keep any raw text if the display hook is unavailable. */ }
        }
        if (card.Enchantment != null) {
            result["enchantment"] = card.Enchantment.Id.ToString();
            result["enchantment_amount"] = card.Enchantment.Amount;
        }
        if (card.Affliction != null) {
            result["affliction"] = card.Affliction.Id.ToString();
            result["affliction_amount"] = card.Affliction.Amount;
        }
        if (targets != null)
        {
            if (card.Owner.Character is MegaCrit.Sts2.Core.Models.Characters.Fool && card.Tags.Contains(CardTag.Shoot))
                result["shoot"] = true;
            if (AllowsOwnerTarget(card)) result["target_type"] = "CustomSingle";
            if (HasCustomTarget(card))
            {
                result["target_type"] = "CustomSingle";
                result["can_play"] = (bool)result["can_play"]! &&
                    (AllowsCustomTarget(card, card.Owner.Creature) || targets.Any(t => t.IsHittable && AllowsCustomTarget(card, t)));
            }
            // Clone display variables: observing must not leave the GUI preview on another target.
            Dictionary<string, decimal> Preview(Creature? target) {
                var vars = card.DynamicVars.Clone(card);
                card.UpdateDynamicVarPreview(CardPreviewMode.Normal, target, vars);
                return vars.Where(v => v.Key.Contains("Damage", StringComparison.OrdinalIgnoreCase)
                    || v.Key.Contains("Block", StringComparison.OrdinalIgnoreCase))
                    .ToDictionary(v => v.Key.ToLowerInvariant(), v => v.Value.PreviewValue);
            }
            try {
                result["preview_stats"] = Preview(null);
                result["preview_by_target"] = targets.Select((t, i) => new { enemy_index = i, stats = Preview(t) }).ToArray();
            }
            catch {
                // Modded variables may lack a preview implementation. Report, do not fabricate.
                result["preview_unavailable"] = true;
            }
        }
        return result;
    }
}
