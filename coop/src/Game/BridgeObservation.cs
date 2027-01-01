using MegaCrit.Sts2.Core.Nodes.Events.Custom.CrystalSphere;
using System.Reflection;
using System.Text.Json.Serialization;
using MegaCrit.Sts2.Core.CardSelection;
using MegaCrit.Sts2.Core.Combat;
using MegaCrit.Sts2.Core.Context;
using MegaCrit.Sts2.Core.Entities.Cards;
using MegaCrit.Sts2.Core.Entities.Creatures;
using MegaCrit.Sts2.Core.Map;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Rooms;
using MegaCrit.Sts2.Core.Nodes.Cards;
using MegaCrit.Sts2.Core.Nodes.Combat;
using MegaCrit.Sts2.Core.Nodes.Rooms;
using MegaCrit.Sts2.Core.Multiplayer.Game;
using MegaCrit.Sts2.Core.Nodes.Screens.CardSelection;
using MegaCrit.Sts2.Core.Nodes.Screens.ScreenContext;
using MegaCrit.Sts2.Core.Runs;

namespace STS2AIAgent.Game;

internal sealed record BridgeOption(string id, object command, [property: JsonIgnore] ActionRequest Native)
{
    public bool spends_tag_team { get; set; }
    [JsonIgnore] internal Action? MenuAction { get; init; }
}

internal sealed class BridgeFrame
{
    public string screen { get; set; } = "UNKNOWN";
    public string reason { get; set; } = "waiting_for_game";
    public bool navigation { get; set; }
    public Dictionary<string, object?>? raw { get; set; }
    public List<BridgeOption> options { get; } = new();
    // Identity guards are trusted control metadata, NEVER actor features.
    [JsonIgnore] public object? RunIdentity { get; set; }
    [JsonIgnore] public object? CombatIdentity { get; set; }
    [JsonIgnore] public List<object> Identities { get; } = new();

    [JsonIgnore] public object[]? LocalHand { get; set; }
    [JsonIgnore] public object[]? LivingTargets { get; set; }

    public void Add(string semantic, string native, object? args = null,
        int? option = null, int? card = null, int? target = null)
    {
        options.Add(new($"choice-{options.Count}", new { cmd = "action", action = semantic, args = args ?? new { } },
            new ActionRequest { action = native, option_index = option, card_index = card, target_index = target }));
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

    // A fresh whitelist, not the upstream agent_view (which includes the run seed).
    public static BridgeFrame BuildBridgeFrame()
    {
        var run = RunManager.Instance.DebugOnlyGetState();
        if (run == null) return BuildLobbyFrame();
        if (!CoopActive()) return new BridgeFrame { reason = "waiting_for_connection" };
        var local = LocalContext.GetMe(run.Players);
        if (local == null || !run.Players.Contains(local))
            return new BridgeFrame { reason = "local_seat_unavailable" };
        RememberClientRun(run);
        if (CombatManager.Instance.IsInProgress &&
            (CombatManager.Instance.DebugOnlyGetState() is not { } current ||
             LocalContext.GetMe(current.Players) != local))
            return new BridgeFrame { reason = "waiting_for_synced_seat" };
        var frame = BuildLocalFrame();
        if (frame.reason == "run_finished") ForgetClientRun();
        if (frame.raw != null) AddTeam(frame, run, local, CombatManager.Instance.DebugOnlyGetState());
        return frame;
    }

    private static BridgeFrame BuildLocalFrame()
    {
        var frame = new BridgeFrame();
        var run = RunManager.Instance.DebugOnlyGetState();
        var screen = ActiveScreenContext.Instance.GetCurrentScreen();
        var combat = CombatManager.Instance.DebugOnlyGetState();
        frame.RunIdentity = run;
        frame.CombatIdentity = CombatManager.Instance.IsInProgress ? combat : null;
        frame.screen = screen switch {
            NChooseABundleSelectionScreen => "CARD_BUNDLE",
            MegaCrit.Sts2.Core.Nodes.Vfx.NByrdEvolutionVfx => "BYRD_EVOLUTION",
            _ => ResolveScreen(screen)
        };
        if (screen != null) frame.Identities.Add(screen);
        if (run == null) return frame;
        if (!CoopActive())
        {
            frame.reason = "waiting_for_connected_host_or_client";
            return frame;
        }
        if (GetOpenModal() != null)
        {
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
            var game = (MegaCrit.Sts2.Core.Events.Custom.CrystalSphereEvent.CrystalSphereMinigame)typeof(NCrystalSphereScreen).GetField("_entity", BindingFlags.NonPublic|BindingFlags.Instance)!.GetValue(sphere)!;
            frame.screen="SPHERE";
            frame.raw=new(){["left"]=game.DivinationCount,["size"]=game.GridSize.ToString(),["tool"]=game.CrystalSphereTool.ToString()};
            if(game.IsFinished){
                var b=sphere.GetNode<MegaCrit.Sts2.Core.Nodes.CommonUi.NProceedButton>("%ProceedButton");
                if(b.IsEnabled && b.IsVisibleInTree()) frame.Add("finish_sphere","finish_sphere");
            }else foreach(var c in sphere.GetNode<Godot.Control>("%Cells").GetChildren().OfType<NCrystalSphereCell>())
            {
                if(c.Entity.IsHidden && c.IsEnabled && c.IsVisibleInTree()){
                    int i=c.Entity.X*100+c.Entity.Y;
                    frame.Add("scry","scry",new {x=c.Entity.X,y=c.Entity.Y},option:i);
                }
            }
            if(frame.options.Count>0)frame.reason="decision_available";
            return frame;
        }
        if (frame.screen is "MAIN_MENU" or "CHARACTER_SELECT" or "CARDS_VIEW" or "UNKNOWN")
        {
            frame.reason = "manual_or_unsupported_screen";
            return frame;
        }
        var player = LocalContext.GetMe(run);
        if (player == null || player.Creature.IsDead || frame.screen == "GAME_OVER")
        {
            frame.reason = frame.screen == "GAME_OVER" ? "run_finished" : "waiting_for_revive_or_team";
            return frame;
        }
        var pcs = player.PlayerCombatState;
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
                deck = player.Deck.Cards.Select((c, i) => PublicCard(c, i)).ToArray(),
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
        // Keep draw composition but canonicalize BEFORE it crosses the HTTP boundary.
        raw["draw_pile_count"] = pcs?.DrawPile.Cards.Count ?? 0;
        raw["draw_pile_public"] = pcs?.DrawPile.Cards.GroupBy(c => c.Id.ToString())
            .OrderBy(g => g.Key, StringComparer.Ordinal)
            .SelectMany(g => Enumerable.Repeat(new { id = g.Key }, g.Count())).ToArray();
        raw["discard_pile"] = pcs?.DiscardPile.Cards.Select((c, i) => PublicCard(c, i)).ToArray();
        raw["exhaust_pile"] = pcs?.ExhaustPile.Cards.Select((c, i) => PublicCard(c, i)).ToArray();
        frame.raw = raw;
        if (screen is NChooseABundleSelectionScreen bundleScreen)
        {
            raw["decision"] = "card_bundle";
            var bundles = VisibleBundles(bundleScreen);
            raw["bundles"] = bundles.Select((bundle, i) => new
            {
                index = i,
                cards = bundle.Bundle.Select((card, cardIndex) => PublicCard(card, cardIndex)).ToArray(),
            }).ToArray();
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
            var targets = BridgeTargetCandidates(targeting);
            // A mod may also open an unrelated picker in a rest room. Only name
            // Mend when the native filter belongs to the actual Mend option.
            var mend = run.CurrentRoom is MegaCrit.Sts2.Core.Rooms.RestSiteRoom &&
                typeof(NTargetManager).GetField("_nodeFilter", BindingFlags.NonPublic | BindingFlags.Instance)
                    ?.GetValue(targeting) is Delegate { Target: MegaCrit.Sts2.Core.Entities.RestSite.MendRestSiteOption };
            if (mend) raw["target_kind"] = "mend";
            frame.Identities.Add(targeting);
            raw["targets"] = targets.Select((n, i) => new {
                target_index = i, player_slot = Seat(run, n.Entity), id = n.Entity.ModelId.ToString(),
                hp = n.Entity.CurrentHp, max_hp = n.Entity.MaxHp,
                heal_preview = mend ? MendPreview(run, n.Entity) : null
            }).ToArray();
            for (int i = 0; i < targets.Length; i++)
            {
                var target = targets[i];
                frame.Identities.Add(target.Node);
                if (Seat(run, target.Entity) is int slot)
                    frame.Add("choose_target", "bridge_choose_target", new { target_index = i, player_slot = slot }, option: i);
                else
                    frame.Add("choose_target", "bridge_choose_target", new { target_index = i }, option: i);
            }
            frame.Add("cancel_target", "bridge_cancel_target");
            frame.reason = "decision_available";
            return frame;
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
            if (chosen != null)
                raw["selected_indices"] = Enumerable.Range(0, choices.Count)
                    .Where(i => chosen.Contains(choices[i].Card)).ToArray();
            raw["can_confirm"] = canConfirm;
            raw["decision"] = "card_select";
            raw["cards"] = choices.Select((choice, i) => PublicCard(choice.Card, i)).ToArray();
            raw["min_select"] = minimum;
            raw["max_select"] = maximum;
            raw["selected_count"] = selectedCount;
            raw["can_skip"] = canSkip;
            raw["selection_context"] = new {
                purpose = prefs?.Prompt?.LocEntryKey switch {
                    "TO_UPGRADE" => "upgrade", "TO_TRANSFORM" => "transform", "TO_ENCHANT" => "enchant",
                    "TO_REMOVE" => "remove", "TO_DISCARD" => "discard", "TO_EXHAUST" => "exhaust",
                    _ => selected.kind.Contains("upgrade") ? "upgrade" : selected.kind.Contains("transform") ? "transform" :
                        selected.kind.Contains("enchant") ? "enchant" : CombatManager.Instance.IsInProgress ? "combat_choice" : "unknown",
                },
                source_zone = selected.kind.StartsWith("combat_hand") ? "hand" :
                    selected.kind.StartsWith("deck_") ? "deck" : "unknown",
                source_id = "unknown", min_select = minimum, max_select = maximum,
                can_skip = canSkip, in_combat = CombatManager.Instance.IsInProgress, provenance = "gui_selector",
            };
            for (var i = 0; i < choices.Count; i++)
            {
                frame.Identities.Add(choices[i].Card);
                if (chosen == null || (selectedCount < maximum && !chosen.Contains(choices[i].Card)))
                    frame.Add("select_cards", "select_deck_card", new { indices = i.ToString() }, option: i);
            }
        }
        else if (CanEndTurn(screen, combat))
        {
            if (RunManager.Instance.ActionExecutor.CurrentlyRunningAction != null || !RunManager.Instance.ActionQueueSet.IsEmpty)
            {
                frame.reason = "waiting_for_action_queue";
                return frame;
            }
            raw["decision"] = "combat_play";
            var queue = pcs!.OrbQueue;
            raw["orb_capacity"] = queue.Capacity;
            raw["orbs"] = queue.Orbs.Select((orb, i) => BuildCombatOrbPayload(orb, i)).ToArray();
            raw["pets"] = pcs.Pets.Where(p => p.IsAlive && p.Monster is MegaCrit.Sts2.Core.Models.Monsters.Osty).Select(p => new {
                id = p.ModelId.ToString(), hp = p.CurrentHp, max_hp = p.MaxHp,
                block = p.Block, powers = PublicPowers(p),
            }).ToArray();
            raw["hand"] = pcs!.Hand.Cards.Select((c, i) => PublicCard(c, i, enemies)).ToArray();
            raw["enemies"] = enemies.Select((e, i) => new {
                instance_id = $"enemy:{i}", combat_id = e.CombatId, id = e.ModelId.ToString(), hp = e.CurrentHp,
                max_hp = e.MaxHp, block = e.Block, is_hittable = e.IsHittable,
                powers = CoopPowers(run, e),
                intents = (HidesIntent(e) || HidesIntent(player.Creature)
                    ? new[] { new { type = "未知", damage = (int?)null, hits = (int?)null } }
                    : BuildEnemyIntentPayloads(e).Select(intent => new {
                    type = intent.intent_type, damage = intent.total_damage, hits = intent.hits,
                }).ToArray()),
            }).ToArray();
            frame.LocalHand = pcs.Hand.Cards.Cast<object>().ToArray();
            frame.LivingTargets = enemies.Cast<object>().ToArray();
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
                else if (c.TargetType == TargetType.AnyAlly)
                {
                    foreach (var idx in GetCardTargetIndices(combat!, c))
                        if (ResolvePlayerTarget(combat!, idx) is { } ally && c.CanPlayTargeting(ally))
                            frame.Add("play_card", "play_card",
                                new { card_index = i, player_slot = Seat(run, ally) }, card: i, target: idx);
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
                else if (potion.TargetType is TargetType.AnyPlayer or TargetType.AnyAlly && PotionRequiresTarget(combat, potion))
                {
                    foreach (var idx in GetPotionTargetIndices(combat, potion))
                        if (ResolvePlayerTarget(combat!, idx) is { } ally && potion.IsValidTarget(ally))
                            frame.Add("use_potion", "use_potion",
                                new { potion_index = i, player_slot = Seat(run, ally) }, option: i, target: idx);
                }
                else if (!PotionRequiresTarget(combat, potion) && potion.TargetType != TargetType.AnyAlly)
                    frame.Add("use_potion", "use_potion", new { potion_index = i }, option: i);
            }
            // Ask v0.115's pure TagTeamPower predicate for each live attack. A global
            // damage multiplier (Flanking, Knockdown) is not a consumable mark.
            var marks = enemies.SelectMany(e => e.Powers)
                .OfType<MegaCrit.Sts2.Core.Models.Powers.TagTeamPower>().ToArray();
            if (marks.Length != 0)
                foreach (var o in frame.options)
                    if (o.Native.action == "play_card" && o.Native.card_index is int slot)
                    {
                        var card = pcs.Hand.Cards[slot];
                        var target = o.Native.target_index is int j && j >= 0 && card.TargetType == TargetType.AnyEnemy
                            ? ResolveEnemyTarget(combat!, j) : null;
                        o.spends_tag_team = marks.Any(p => p.ModifyCardPlayCount(card, target, 1) > 1);
                    }
            frame.Add("end_turn", "end_turn");
        }
        else if (CanChooseRewardCard(screen) || screen is NCardRewardSelectionScreen)
        {
            raw["decision"] = "card_reward";
            var cards = GetCardRewardOptions(screen);
            raw["cards"] = cards.Select((h, i) => PublicCard(h.CardModel!, i)).ToArray();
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
            if (CanProceed(screen)) frame.Add("ui_proceed", "proceed");
        }
        else if (GetMerchantInventoryScreen(screen)?.IsOpen == true)
        {
            var shop = BuildShopPayload(screen)!;
            raw["decision"] = "shop";
            raw["merchant_sync"] = true;
            var entries = GetMerchantCardEntries(screen).ToList();
            raw["cards"] = shop.cards.Select(c => {
                var card = entries[c.index].CreationResult?.Card;
                var row = card != null ? PublicCard(card, c.index) : new Dictionary<string, object?> { ["id"] = c.card_id, ["index"] = c.index };
                row["card_cost"] = row.GetValueOrDefault("cost");
                row["cost"] = c.price;
                row["is_stocked"] = c.is_stocked;
                row["on_sale"] = c.on_sale;
                return row;
            }).ToArray();
            raw["relics"] = shop.relics.Select(r => new { index = r.index, id = "RELIC." + r.relic_id, cost = r.price, is_stocked = r.is_stocked }).ToArray();
            raw["potions"] = shop.potions.Select(p => new { index = p.index, id = "POTION." + p.potion_id, cost = p.price, is_stocked = p.is_stocked }).ToArray();
            raw["card_removal_cost"] = shop.card_removal?.available == true && !shop.card_removal.used ? (int?)shop.card_removal.price : null;
            foreach (var c in shop.cards.Where(c => c.is_stocked && c.enough_gold))
                frame.Add("buy_card", "buy_card", new { card_index = c.index }, option: c.index);
            foreach (var r in shop.relics.Where(r => r.is_stocked && r.enough_gold))
                frame.Add("buy_relic", "buy_relic", new { relic_index = r.index }, option: r.index);
            if (player.PotionSlots.Any(p => p == null))
                foreach (var p in shop.potions.Where(p => p.is_stocked && p.enough_gold))
                    frame.Add("buy_potion", "buy_potion", new { potion_index = p.index }, option: p.index);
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
                    foreach (var (potion, index) in player.PotionSlots.Select((p, i) => (p, i)))
                        if (potion != null && CanDiscardPotionAtIndex(run, index))
                            frame.Add("discard_potion", "discard_potion", new { potion_index = index }, option: index);
                if (frame.options.Count == 0) frame.reason = "manual_unclaimable_reward";
            }
            else if (rewards?.can_proceed == true && CanCollectRewardsAndProceed(screen))
                frame.Add("ui_proceed_rewards", "proceed_rewards_only");
            else if (CanOpenChest(screen)) frame.Add("ui_open_chest", "open_chest");
            else if (chest?.relic_options.Length > 0 && CanChooseTreasureRelic(screen))
            {
                raw["treasure_relics"] = chest.relic_options;
                foreach (var relic in chest.relic_options)
                    frame.Add("vote_relic", "choose_treasure_relic", new { relic_index = relic.index }, option: relic.index);
                frame.Add("skip_relic", "coop_skip_relic");
            }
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

    // Mend uses campfire avatars. Their on-screen order can differ from run seats.
    // Use the same native candidate list for the offer and its guarded execution.
    internal readonly record struct PickerTarget(Godot.Node Node, Creature Entity);

    private static int? MendPreview(RunState run, Creature creature)
    {
        var ally = run.Players.FirstOrDefault(p => p.Creature == creature);
        if (ally == null) return null;
        try
        {
            var heal = MegaCrit.Sts2.Core.Entities.RestSite.MendRestSiteOption.GetHealAmount(ally);
            // Match Creature.HealInternal / SetCurrentHpInternal. A mod can still heal more afterwards.
            return (int)Math.Min(creature.CurrentHp + heal, creature.MaxHp) - creature.CurrentHp;
        }
        catch (Exception) { return null; } // Optional preview. Never replace a mod hook with a fixed percentage.
    }

    internal static PickerTarget[] BridgeTargetCandidates(NTargetManager picker)
    {
        if (NRestSiteRoom.Instance is { } room && room.IsVisibleInTree() &&
            RunManager.Instance.DebugOnlyGetState() is { } run)
        {
            return room.characterAnims
                .Where(n => Godot.GodotObject.IsInstanceValid(n) && n.IsVisibleInTree() &&
                    n.Player != null && picker.AllowedToTargetNode(n) && Seat(run, n.Player.Creature) != null)
                .Select(n => new PickerTarget(n, n.Player.Creature))
                .OrderBy(t => Seat(run, t.Entity))
                .ToArray();
        }
        return NCombatRoom.Instance?.CreatureNodes
            .Where(n => n.IsVisibleInTree() && n.Entity.IsHittable && picker.AllowedToTargetNode(n))
            .Select(n => new PickerTarget(n, n.Entity))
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

    private static bool HidesIntent(Creature c) => c.Powers.Any(p =>
        p.Id.Entry.Contains("HIDDEN_INTENT") || p.Id.Entry.Contains("HIDE_INTENT") ||
        p.Id.Entry.Contains("INTENT_HIDDEN"));

    private static object[] PublicPowers(Creature creature) => creature.Powers.Select(p => (object)new {
        id = p.Id.ToString(), name = p.Id.Entry, amount = p.Amount,
    }).ToArray();

    private static Dictionary<string, object?> PublicCard(CardModel card, int index, List<Creature>? targets = null, bool includeSpecs = true)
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
            ["runtime_specs"] = includeSpecs ? Sts2CoopPlayer.RuntimeEffectProjection.Build(card) : null,
        };
        try { result["description"] = card.Description.GetRawText(); }
        catch { result["description"] = ""; }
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
