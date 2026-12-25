using MegaCrit.Sts2.Core.Combat;
using MegaCrit.Sts2.Core.Context;
using MegaCrit.Sts2.Core.Entities.Cards;
using MegaCrit.Sts2.Core.Entities.Creatures;
using MegaCrit.Sts2.Core.Entities.Players;
using MegaCrit.Sts2.Core.GameActions;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Models.Powers;
using MegaCrit.Sts2.Core.Nodes.Screens.ScreenContext;
using MegaCrit.Sts2.Core.Runs;
using Sts2CoopPlayer;

namespace STS2AIAgent.Game;

// A single short-lived offer. Bind actual native objects while the observed hand is visible.
// No polling or mid-queue decisions. The game's own queue resolves or cancels each action.
internal sealed class NativeSequence(CombatState combat, Player me, int turn)
{
    private sealed record Play(CardModel Card, Creature? Target);
    private readonly Dictionary<string,Play> _plays = new();
    private readonly Dictionary<string,int> _slots = new();
    private readonly long _created = Environment.TickCount64;
    public string Id { get; } = Guid.NewGuid().ToString("N")[..12];

    public static NativeSequence? Offer(BridgeFrame frame)
    {
        if (frame.raw?.GetValueOrDefault("decision") as string != "combat_play" ||
            frame.CombatIdentity is not CombatState state || !frame.options.Any(o => o.Native.action == "end_turn") ||
            LocalContext.GetMe(state) is not { PlayerCombatState: { } pc } player)
            return null;
        var offer = new NativeSequence(state, player, pc.TurnNumber);
        var living = state.Enemies.Where(e => e.IsAlive).ToList();
        foreach (var opt in frame.options)
        {
            var req = opt.Native;
            if (req.action != "play_card" || req.card_index is not int slot) continue;
            var card = pc.Hand.Cards[slot];
            var target = GameActionService.ResolveCardTarget(req, state, card);
            var key = slot.ToString();
            if (target != null)
            {
                if (card.TargetType == TargetType.AnyAlly)
                {
                    var ally = state.RunState.Players.Single(p => p.Creature == target);
                    key += ":@" + state.RunState.GetPlayerSlotIndex(ally);
                }
                else key += ":" + living.IndexOf(target);
            }
            offer._slots.Add(key,slot);
            offer._plays.Add(key,new Play(card,target));
        }
        return offer;
    }

    public void Validate(string[] keys, bool spendTag)
    {
        SequenceRules.Validate(keys,_slots);
        if (Environment.TickCount64 - _created > 30000 || !GameStateService.CoopActive() ||
            !ReferenceEquals(CombatManager.Instance.DebugOnlyGetState(),combat) ||
            LocalContext.GetMe(combat) != me || me.PlayerCombatState?.TurnNumber != turn ||
            GameStateService.GetOpenModal() != null ||
            !GameStateService.CanEndTurn(ActiveScreenContext.Instance.GetCurrentScreen(),combat))
            throw new InvalidOperationException("not_current_local_turn");
        foreach (var key in keys)
        {
            if (key == "e") continue;
            var (card, target) = _plays[key];
            if (!me.PlayerCombatState.Hand.Cards.Contains(card) || !card.CanPlayTargeting(target))
                throw new InvalidOperationException("card_or_target_unavailable");
            if (!spendTag && combat.Enemies.Where(e => e.IsAlive).SelectMany(e => e.Powers).OfType<TagTeamPower>()
                .Any(p => p.ModifyCardPlayCount(card, card.TargetType == TargetType.AnyEnemy ? target : null, 1) > 1))
                throw new InvalidOperationException("tag_team_reserved");
        }
    }

    public object Enqueue(string[] keys, string requestId)
    {
        var submitted = new List<string>();
        foreach (var key in keys)
        {
            if (key == "e")
                RunManager.Instance.ActionQueueSynchronizer.RequestEnqueue(new EndPlayerTurnAction(me, turn));
            else
            {
                var play = _plays[key];
                if (!play.Card.TryManualPlay(play.Target)) break;
            }
            submitted.Add(key);
        }
        return new { status = submitted.Count == keys.Length ? "submitted" : "partial",
            request_id = requestId, submitted };
    }
}
