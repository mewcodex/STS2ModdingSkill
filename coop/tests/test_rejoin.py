"""Scripted local menus. No Steam operations or use of local game data."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from test_coop import coop, fixture


def option(n, action, **args):
    return dict(id=f"choice-{n}", command=dict(action=action, args=args))


def lobby(screen, *options, **extra):
    return dict(observed_at=10, control=dict(session="menu", revision=4, combat="",
                ready=True, sequence=None, quicksl_auto=False),
                frame=dict(screen=screen, reason="decision_available", options=list(options),
                raw=dict(decision="coop_lobby", rejoin_available=True, **extra)))


def route():
    return [
        lobby("DISCONNECTED", option(4, "ack_host_left"), disconnect="host_left"),
        lobby("MAIN_MENU", option(0, "open_multiplayer")),
        lobby("MULTIPLAYER", option(1, "open_friends")),
        lobby("FRIENDS", option(0, "join_friend", name="A", previous_host=False),
            option(3, "join_friend", name="A", previous_host=True), option(5, "refresh_friends")),
        lobby("LOAD_MULTIPLAYER", option(7, "ready_saved_run"), network_role="Client", self_slot=3,
            ascension=10, saved_run=dict(same_run=True, act=2, floor=11, character="C",
            hp=56, max_hp=74, gold=107, connected=4, players=6, ready=False)),
    ]


class Script:
    def __init__(self, screens):
        self.screens = screens
        self.posts = []
        self.i = 0

    def call(self, name, data):
        self.posts.append((name, data))
        if name == "arm":
            return {"status": "armed"}
        if name == "action":
            self.i += 1
            return {"status": "pending", "executed": True}
        raise AssertionError(name)

    def observe(self, sequence=False):
        return self.screens[self.i]


class Rejoin(unittest.TestCase):
    def run_script(self, screens):
        self.api = Script(screens)
        self.log = []
        return coop.execute(self.api, screens[0], ["rejoin"], self.log.append)

    def test_one_explicit_path_previous_host_by_identity_not_display_name(self):
        finish = fixture()
        finish["control"]["sequence"] = "123456abcdff"
        path = route()
        status, obs = self.run_script(path + [finish])
        self.assertIs(obs, finish)
        self.assertIn("提交准备", status)
        self.assertEqual([n for n, _ in self.api.posts], ["arm", "action"] * 5)
        self.assertEqual([d["option_id"] for n, d in self.api.posts if n == "action"],
                         ["choice-4", "choice-0", "choice-1", "choice-3", "choice-7"])
        self.assertEqual([r["screen"] for r in self.log], [p["frame"]["screen"] for p in path])
        self.assertIn("rejoin", coop.render(path[0], loop=True))
        log = coop.render(path[-1], loop=True)
        self.assertIn("我3 C 56/74 金107", log)
        self.assertIn("到场4/6", log)

    def test_never_guess_or_click_generic_popups(self):
        pop, main, _, friends, saved = route()
        for s, change in [
                (pop, {"disconnect": "timeout"}), (main, {"rejoin_available": False}),
                (saved, {"network_role": "Host"}), (saved, {"saved_run": {"same_run": False}}),
                (saved, {"saved_run": {"same_run": None}}),
                (saved, {"saved_run": {"same_run": True, "ready": True}}),
                (lobby("CHARACTER_SELECT", option(0, "ready")), {}),
                (lobby("UNKNOWN", option(0, "confirm_modal")), {}),
                (lobby("FRIENDS", option(0, "join_friend", name="A")), {}),
                (lobby("FRIENDS", *friends["frame"]["options"], option(2, "join_friend", previous_host=True)), {})]:
            with self.subTest(change=change, screen=s["frame"]["screen"]):
                initial = deepcopy(s)
                initial["frame"]["raw"].update(change)
                self.run_script([initial])
                self.assertEqual(self.api.posts, [])

    def test_no_retry_on_unchanged_screen_ambiguous_ack_or_stale_action(self):
        pop, main, _, _, _ = route()
        self.run_script([pop, pop])
        self.assertEqual(len(self.log), 1)
        with patch.object(coop, "act", return_value={"status": "unconfirmed"}) as post:
            with patch.object(coop, "observe_menu", return_value=main):
                self.run_script([pop, main])
            self.assertEqual(post.call_count, 1)
        with patch.object(coop, "act", side_effect=RuntimeError("HTTP 409")) as post:
            with self.assertRaisesRegex(RuntimeError, "409"):
                self.run_script([pop, main])
            self.assertEqual(post.call_count, 1)

    def test_wait_reports_unhandled_dialog_without_spinning(self):
        screen = lobby("UNKNOWN")
        screen["frame"].update(reason="manual_modal_required", raw=None)
        screen["control"]["ready"] = False
        api = Script([screen])
        with patch.object(coop.time, "sleep", side_effect=AssertionError("waited")):
            why, _ = coop.execute(api, screen, ["wait", "ready", "30"], None)
        self.assertEqual(why, "manual_modal_required")
        self.assertEqual(api.posts, [])

    def test_quicksl_is_separate_and_on_checks_original_revision(self):
        obs = fixture()
        obs["control"]["sequence"] = "123456abcdef"
        api = Script([obs])
        with patch.object(api, "call", return_value={"quicksl_auto": True}) as post:
            coop.execute(api, obs, ["quicksl", "on"], None)
            post.assert_called_once_with("quicksl", dict(approve=True, check=False, session="S", revision=42))
            coop.execute(api, obs, ["quicksl", "off"], None)
            post.assert_called_with("quicksl", dict(approve=False, check=False))
            coop.execute(api, obs, ["quicksl", "check"], None)
            post.assert_called_with("quicksl", dict(approve=False, check=True))
            with self.assertRaises(ValueError):
                coop.execute(api, obs, ["quicksl", "other"], None)
            self.assertEqual(post.call_count, 3)
