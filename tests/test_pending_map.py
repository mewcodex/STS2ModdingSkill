"""No server or actual game. A second observation never authorizes another click."""
import copy
import unittest

from test_chains import Recorded, option, reward, run, screen, selection
from test_batch_draft import untargeted


class Transition(Recorded):
    def __init__(self, drift=None, ack="pending"):
        start = reward()
        node = screen(
            "MAP", "map_select", [option("select_map_node", row=2, col=3)],
            choices=[dict(row=2, col=3, type="RestSite", marked=False)],
        )
        for x in (start, node):
            x["frame"]["raw"]["player"] = dict(hp=22, gold=97, potions=[])
        super().__init__(start, node, selection())
        self.drift = drift
        self.ack = ack
        self.reads = 0

    def get(self, ready=True):
        obs = super().get()
        if not ready:
            self.reads += 1
            if self.drift:
                self.drift(obs)
        return obs

    def apply(self, obs, opt):
        super().apply(obs, opt)
        return self.ack if len(self.calls) == 1 else self.status


class PendingMap(unittest.TestCase):
    command = "chain next map:2:3:RestSite"

    def stopped(self, api, reads=0):
        self.assertIn("1/2", run(api, self.command))
        self.assertEqual(api.calls, [option("ui_proceed_rewards")["command"]])
        self.assertEqual(api.reads, reads)

    def test_stable_ready_map_only(self):
        for status, reads in [("pending", 1), ("completed", 0)]:
            api = Transition(ack=status)
            self.assertEqual(run(api, self.command), "completed")
            self.assertEqual(api.reads, reads)
            self.assertEqual([c["action"] for c in api.calls], ["ui_proceed_rewards", "select_map_node"])
        for status in ["rejected", "timeout", "unknown"]:
            self.stopped(Transition(ack=status))

    def test_conflicting_observation_never_retries(self):
        for drift in [
            lambda o: o["control"].update(session="other"),
            lambda o: o["control"].update(revision=3),
            lambda o: o["control"].update(ready=False),
            lambda o: o["frame"].update(reason="loading"),
            lambda o: o["frame"]["raw"]["choices"][0].update(type="Elite"),
            lambda o: o["frame"]["options"].clear(),
            lambda o: o["frame"]["raw"].update(rewards=[{}]),
        ]:
            self.stopped(Transition(drift), 1)

    def test_failed_read_never_retries(self):
        def timeout(obs):
            raise TimeoutError("read failed")
        api = Transition(timeout)
        with self.assertRaises(RuntimeError):
            run(api, self.command)
        self.assertEqual(len(api.calls), 1)
        self.assertEqual(api.reads, 1)

    def test_room_route_and_player_are_bound(self):
        for change in [
            lambda o: o["control"].update(session="new"),
            lambda o: o["control"].update(revision=1),
            lambda o: o["control"].update(ready=False),
            lambda o: o["frame"].update(screen="EVENT"),
            lambda o: o["frame"]["raw"].update(decision="unexpected"),
            lambda o: o["frame"]["raw"]["context"].update(boss={"id": "second"}),
            lambda o: o["frame"]["raw"]["context"].update(floor=4),
            lambda o: o["frame"]["raw"]["context"].update(act=2),
            lambda o: o["frame"]["raw"]["player"].update(hp=21),
            lambda o: o["frame"]["raw"].update(blocked_potion=True),
            lambda o: o["frame"]["raw"].update(rewards=[{}]),
            lambda o: o["frame"]["raw"]["choices"][0].update(marked=True),
            lambda o: o["frame"]["raw"]["choices"][0].update(type="Elite"),
            lambda o: o["frame"]["raw"]["choices"][0].update(col=0),
            lambda o: o["frame"]["options"].append(option("ui_claim_reward", reward_index=0)),
            lambda o: o["frame"]["options"].append(option("select_map_node", row=2, col=3)),
        ]:
            api = Transition()
            change(api.frames[1])
            self.stopped(api)

    def test_no_skip_or_pending_generalization(self):
        api = Transition()
        api.frames[0] = reward("Potion")
        with self.assertRaises(ValueError):
            run(api, self.command)
        self.assertFalse(api.calls)
        api = Transition()
        api.frames[0] = screen("EVENT", "navigation", [option("ui_proceed")])
        self.assertIn("pending", run(api, self.command))
        self.assertEqual((len(api.calls), api.reads), (1, 0))
        api = Transition()
        api.frames.insert(0, reward("Gold"))
        api.frames[1]["control"]["revision"] = 2
        api.frames[2]["control"]["revision"] = 3
        api.status = "pending"
        api.ack = "completed"
        self.assertIn("2/2 pending", run(api, "chain gold next"))
        self.assertEqual((len(api.calls), api.reads), (2, 0))

    def test_reassess_target_after_group_damage(self):
        a, b, c = untargeted(True)
        for obs in (a, b):
            es = obs["frame"]["raw"]["enemies"]
            es.append(copy.deepcopy(es[0]))
        a["frame"]["options"][3] = option("play_card", card_index=2, target_index=1)
        b["frame"]["options"][0] = option("play_card", card_index=1, target_index=1)
        for guard, count in [("", 1), ("?t1=15", 1), ("?t0=15,t1=16", 1), ("?t0=15,t1=15", 2)]:
            api = Recorded(a, b, c)
            result = run(api, "chain 1 3" + guard)
            self.assertEqual(len(api.calls), count, result)
