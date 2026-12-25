using MegaCrit.Sts2.Core.Combat;
using MegaCrit.Sts2.Core.Context;
using MegaCrit.Sts2.Core.Entities.Creatures;
using MegaCrit.Sts2.Core.Entities.Players;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Multiplayer.Game;
using MegaCrit.Sts2.Core.Runs;

namespace STS2AIAgent.Game;

internal static partial class GameStateService
{
    // Never serialize native objects, user IDs, future draws or pending remote inputs.
    // Native host/client decisions are local, including when slot 0 is another player.
    internal static bool CoopActive() =>
        RunManager.Instance.NetService is { IsConnected: true, Type: NetGameType.Host or NetGameType.Client };

    private static int? Seat(RunState run, Creature? creature) =>
        creature != null && run.Players.FirstOrDefault(p => p.Creature == creature) is { } p
            ? run.GetPlayerSlotIndex(p) : null;

    private static object[] CoopPowers(RunState run, Creature creature) =>
        creature.Powers.Select(p => (object)new {
            id = p.Id.ToString(), name = p.Id.Entry, amount = p.Amount,
            source_slot = Seat(run, p.Applier)
        }).ToArray();

    private static object TeamCard(CardModel card, int index, bool active)
    {
        // Don't run local UI previews for somebody else's hand.
        try
        {
            var fields = PublicCard(card, index, includeSpecs: false);
            fields.Remove("runtime_specs");
            fields["can_play"] = active && card.CanPlay(out _, out _);
            return fields;
        }
        catch (Exception)
        {
            return new { index, id = card.Id.ToString(), type = card.Type.ToString(),
                target_type = card.TargetType.ToString(), unknown = true, can_play = false };
        }
    }

    private static void AddTeam(BridgeFrame frame, RunState run, Player local, CombatState? combat)
    {
        var rm = RunManager.Instance;
        var raw = frame.raw!;
        var live = combat != null && CombatManager.Instance.IsInProgress;
        var players = run.Players.OrderBy(run.GetPlayerSlotIndex).ToArray();
        frame.Identities.Add(local);
        raw["self_slot"] = run.GetPlayerSlotIndex(local);
        raw["network_role"] = rm.NetService.Type.ToString();
        if (live) raw["action_sequence"] = rm.ActionQueueSet.NextActionId;
        raw["team"] = players.Select(p => {
            var pc = live ? p.PlayerCombatState : null;
            var ready = pc != null && CombatManager.Instance.IsPlayerReadyToEndTurn(p);
            var active = pc?.Phase == PlayerTurnPhase.Play && p.Creature.IsAlive && !ready;
            frame.Identities.Add(p);
            if (pc != null) frame.Identities.AddRange(pc.Hand.Cards);
            return new {
                slot = run.GetPlayerSlotIndex(p), self = p == local, character = p.Character.Id.Entry,
                hp = p.Creature.CurrentHp, max_hp = p.Creature.MaxHp, block = p.Creature.Block,
                alive = p.Creature.IsAlive, energy = pc?.Energy, stars = pc?.Stars,
                phase = pc?.Phase.ToString(), ready, active,
                powers = CoopPowers(run, p.Creature),
                hand = pc == null || p == local ? null :
                    pc.Hand.Cards.Select((card, index) => TeamCard(card, index, active)).ToArray()
            };
        }).ToArray();
        if (live && local.PlayerCombatState != null && !raw.ContainsKey("hand"))
            raw["hand"] = local.PlayerCombatState.Hand.Cards.Select((card, i) => TeamCard(card, i, false)).ToArray();

        if (raw.GetValueOrDefault("decision") as string == "map_select")
        {
            var sync = rm.MapSelectionSynchronizer;
            raw["map_votes"] = players.Select(p => {
                var v = sync.GetVote(p);
                return new { slot = run.GetPlayerSlotIndex(p), col = v?.coord.col, row = v?.coord.row };
            }).ToArray();
            if (sync.GetVote(local) != null) WaitForTeam(frame, "map_vote_submitted");
        }
        else if (raw.GetValueOrDefault("decision") as string == "event_choice" && rm.EventSynchronizer.IsShared)
        {
            var sync = rm.EventSynchronizer;
            raw["event_votes"] = players.Select(p => new {
                slot = run.GetPlayerSlotIndex(p), option_index = sync.GetPlayerVote(p)
            }).ToArray();
            if (sync.GetPlayerVote(local) != null) WaitForTeam(frame, "event_vote_submitted");
        }
        else if (raw.ContainsKey("treasure_relics"))
        {
            var sync = rm.TreasureRoomRelicSynchronizer;
            raw["relic_votes"] = players.Select(p => {
                var v = sync.GetPlayerVote(p);
                return new { slot = run.GetPlayerSlotIndex(p), voted = v.voteReceived, relic_index = v.index };
            }).ToArray();
            if (sync.GetPlayerVote(local).voteReceived) WaitForTeam(frame, "relic_vote_submitted");
        }
        if (live && local.PlayerCombatState != null && CombatManager.Instance.IsPlayerReadyToEndTurn(local)
            && (frame.options.Count == 0 || raw.GetValueOrDefault("decision") as string == "combat_play"))
            WaitForTeam(frame, "local_turn_submitted");
    }

    private static void WaitForTeam(BridgeFrame frame, string reason)
    {
        frame.options.Clear();
        frame.reason = reason;
    }
}
