"""Stamped, bounded automatic travel. All frames use synthetic public information."""
from copy import deepcopy
import unittest

from test_quick import quick, step, option, capture
from test_chains import screen
import chains
import brief


def build(name, kind, action, args=None, **extra):
    x = screen(name, kind, [dict(id="choice-0", **option(action, **(args or {})))],
               player=dict(hp=45, max_hp=80, block=0, gold=123, powers=[]))
    x['frame']['raw'].update(extra)
    x["control"].update(busy=False, armed=False)
    return x


def event(end=True):
    return build("EVENT", "event_choice", "choose_option", {"option_index":0},
                 event_finished=end, options=[dict(index=0, title="下一步", text_key="PROCEED",
                 description="", is_locked=False, is_proceed=True, will_kill_player=False, has_relic_preview=False)])


def road():
    return build("MAP", "map_select", "select_map_node", dict(row=4,col=2),
                 choices=[dict(row=4,col=2,type="Monster",marked=True)])


def frames(*xs):
    for i,x in enumerate(xs):
        x["control"].update(revision=i+1)
    return xs


class Api:
    def __init__(self, *xs, status="completed", stop=False):
        self.xs = frames(*xs)
        self.actions = []
        self.status = status
        self.stop = stop

    def get(self, ready=True):
        return deepcopy(self.xs[min(len(self.actions),len(self.xs)-1)])

    def apply(self, obs, opt):
        assert step.key(obs) == step.key(self.get()) and opt in obs["frame"]["options"]
        self.actions.append((opt["command"]["action"], bool(obs.get("_automatic"))))
        return self.status

    def before_chain_step(self, obs, opt):
        if self.stop and obs["frame"]["screen"] == "MAP":
            raise ValueError("handoff")


class AutoAdvance(unittest.TestCase):
    def test_clear_menu_only(self):
        self.assertEqual(chains.no_choice(road())[0], "map:4:2*")
        self.assertEqual(chains.no_choice(event())[0], "next")
        self.assertIsNone(chains.no_choice(event(False)))
        for k, v in dict(will_kill_player=True, text_key="PAY", description="pay 2",
                         is_locked=True, has_relic_preview=True, is_proceed=False, extra=1).items():
            obs = event()
            obs["frame"]["raw"]["options"][0][k] = v
            self.assertIsNone(chains.no_choice(obs))
        for k, v in (("ready", False), ("busy", True), ("armed", True), ("counter_flashing", True)):
            obs = road()
            obs["control"][k] = v
            self.assertIsNone(chains.no_choice(obs))
        for field, value in dict(blocked_potion=1, rewards=[{}], targets=[{}],
                                 choices=[dict(row=4,col=0)], cards=[{}], options=[{}]).items():
            obs = road()
            obs["frame"]["raw"][field] = value
            self.assertIsNone(chains.no_choice(obs))
        a = road()
        a["frame"]["raw"]["choices"] *= 2
        self.assertIsNone(chains.no_choice(a))
        a = road()
        a["frame"]["raw"]["context"].update(act=2, floor=0)
        self.assertIsNone(chains.no_choice(a))
        a["frame"]["raw"]["choices"][0].update(row=0,type="Ancient")
        a["frame"]["options"][0]["command"]["args"].update(row=0)
        self.assertTrue(chains.no_choice(a))

    def test_console_only_and_boundary(self):
        for stop, manual in ((True, False), (False, True), (False, False)):
            api = Api(event(False), event(), road(), event(False), stop=stop)
            console = quick.Console(api)
            capture(console.interact, "brief")
            if manual:
                capture(console.interact, "auto off")
            self.assertFalse(api.actions)
            capture(console.interact, "0")
            expect = [("choose_option", False)]
            if not manual:
                expect.append(("choose_option", True))
                if not stop:
                    expect.append(("select_map_node", True))
            self.assertEqual(api.actions, expect)
            if manual:
                capture(console.interact, "go")
                self.assertEqual(len(api.actions), 3)
        api = Api(event(False),event(),road())
        console = quick.Console(api)
        capture(console.handle, "0", step.key(api.get()))
        self.assertEqual(api.actions,[("choose_option",False)])

    def test_stale_and_unconfirmed(self):
        api = Api(event(), road(), status="pending")
        c = quick.Console(api)
        capture(c.interact, "brief")
        api.xs[0]["control"]["revision"] += 1
        capture(c.interact, "go")
        self.assertFalse(api.actions)
        capture(c.interact, "go")
        self.assertEqual(len(api.actions), 1)
        for change in (dict(revision=1), dict(session="new")):
            api = Api(event(),road())
            api.xs[1]["control"].update(change)
            c = quick.Console(api)
            capture(c.advance, api.get())
            self.assertEqual(len(api.actions), 1)

    def test_empty_reward_pending_only_verified_map(self):
        for blocked in (False, True):
            reward = build("REWARD","navigation","ui_proceed_rewards")
            api = Api(reward,road(),event(False),status="pending")
            if blocked:
                api.xs[1]["frame"]["raw"]["player"]["hp"] -= 1
            capture(quick.Console(api).advance, api.get())
            self.assertEqual(len(api.actions), 1 if blocked else 2)
        for key in ("rewards", "blocked_potion", "cards"):
            x = build("REWARD", "navigation", "ui_proceed_rewards", **{key:[1]})
            self.assertIsNone(chains.no_choice(x))

    def test_never_throw_or_choose(self):
        for kind, effect in (("real", "100金"), ("fake", "立即开战")):
            f = build("SHOP","navigation","throw_at_merchant",dict(merchant=kind,potion_index=0))
            self.assertIn(effect,brief.menu(f["frame"])[2])
            self.assertIsNone(chains.no_choice(f))
        for screen, action in (("SHOP","ui_proceed"), ("SHOP","ui_open_shop"), ("EVENT","ui_proceed"),
                ("REST","choose_option"), ("CHEST","ui_open_chest"), ("CARD_SELECTION","skip_card_reward")):
            self.assertIsNone(chains.no_choice(build(screen, "navigation", action)))
