"""Offline timing checks for the real Python read and submission paths."""

from io import BytesIO
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


def frame(rev=1, ready=False):
    return dict(
        control=dict(ready=ready, busy=False, revision=rev, session="test"),
        operation_timing=dict(min_operation_interval_ms=0, remaining_wait_ms=0, in_flight=False),
        frame=dict(screen="COMBAT", options=[dict(id="choice-0")]),
    )


class PollingTest(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            here = Path(folder)
            script = here / "play.py"
            script.write_bytes((Path(__file__).resolve().parents[1] / "client/play.py").read_bytes())
            (here / "pid.txt").write_text("42")
            (here / "Sts2ModelPlayer").mkdir()
            (here / "Sts2ModelPlayer/connection-42.json").write_text(
                json.dumps(dict(url="http://127.0.0.1:18276", pid=42))
            )
            self.api = runpy.run_path(str(script))["get"].__globals__
        self.now, self.sleeps, self.requests, self.saved = 0.0, [], [], []
        self.api.update(time=self, _remember_ready=self.saved.append, log=lambda *args: None)

    def monotonic(self):
        return self.now

    def time(self):
        return 1000 + self.now

    def sleep(self, duration):
        self.sleeps.append(round(duration, 3))
        self.now += duration

    def apply(self, obs, status, action="play_card"):
        def send(path, payload):
            self.requests.append(path)
            return dict(status=status)

        self.api.update(request=send)
        self.assertEqual(self.api["apply"](obs, dict(id="choice-0", command={"action": action})), status)
        self.assertEqual(self.requests, ["/arm", "/action"])

    def test_only_rejected_observation_get_is_a_startup_conflict(self):
        self.api["config"]["token"] = "test"
        rejected = b'{"error":"request_rejected","message":"request_rejected","executed":null}'
        for path, payload, code, body, transient in (
            ("/observation?card_text=reward", None, 409, rejected, True),
            ("/observation", None, 409, rejected, True),
            ("/observation", {}, 409, rejected, False),
            ("/observation", None, 403, rejected, False),
            ("/observation", None, 409, b'{"error":"wrong_session"}', False),
            ("/observation", None, 409, b'not json', False),
            ("/arm", {}, 409, rejected, False),
            ("/action", {}, 409, rejected, False),
        ):
            error = HTTPError(self.api["url"] + path, code, "", {}, BytesIO(body))
            with self.subTest(path=path, code=code, transient=transient), \
                    patch.object(self.api["opener"], "open", side_effect=error) as opened, \
                    self.assertRaises(RuntimeError) as raised:
                self.api["request"](path, payload)
            self.assertEqual(isinstance(raised.exception, self.api["ObservationConflict"]), transient)
            opened.assert_called_once()

    def test_only_explicit_zero_interval_and_completed_can_skip_delay(self):
        for action, interval, sleep in [
            ("completed", 0, []),
            ("completed", 500, [0.08]),
            ("pending", 0, [0.08]),
            ("completed", None, [0.08]),
            ("completed", False, [0.08]),
        ]:
            self.sleeps.clear()
            self.requests.clear()
            obs = frame(ready=True)
            if interval is None:
                del obs["operation_timing"]
            else:
                obs["operation_timing"]["min_operation_interval_ms"] = interval
            self.apply(obs, action)
            self.assertEqual(self.sleeps, sleep)

    def test_zero_interval_observes_immediately_but_only_returns_server_ready(self):
        self.apply(frame(ready=True), "completed")
        times = []

        def read(path):
            self.assertEqual(path, "/observation")
            times.append(round(self.now, 3))
            return frame(2, ready=len(times) == 4)

        self.api.update(request=read)
        result = self.api["get"](ready=True)
        self.assertEqual(times, [0.0, 0.08, 0.202, 0.292])
        self.assertTrue(result["control"]["ready"])
        self.assertEqual(self.saved, [result])

    def test_end_turn_and_cooldown_keep_the_backoff(self):
        self.apply(frame(ready=True), "completed", "end_turn")
        self.assertEqual(self.sleeps, [0.08])
        for field, value in [("in_flight", True), ("remaining_wait_ms", 10)]:
            self.requests.clear()
            self.sleeps.clear()
            obs = frame(ready=True)
            obs["operation_timing"][field] = value
            self.apply(obs, "completed")
            self.assertEqual(self.sleeps, [0.08])

    def test_new_revision_resets_wait_and_never_retries_a_click(self):
        self.apply(frame(ready=True), "completed")
        values = iter([frame(1), frame(2), frame(2), frame(3), frame(3, True)])
        self.api.update(request=lambda path: next(values))
        self.assertEqual(self.api["get"](ready=True)["control"]["revision"], 3)
        self.assertEqual(self.sleeps, [0.08, 0.09, 0.09, 0.09])
        self.assertEqual(len(self.saved), 1)

    def test_slow_transition_rejoins_original_schedule_and_hint_expires(self):
        self.apply(frame(ready=True), "completed")
        empty = frame()
        empty["frame"]["options"] = []
        values = iter([empty, frame(2), frame(2), frame(2, True)])
        self.api.update(request=lambda path: next(values))
        self.api["get"](ready=True)
        self.assertEqual(self.sleeps, [0.08, 0.09, 0.09])
        self.requests.clear()
        self.sleeps.clear()
        self.apply(frame(ready=True), "completed")
        self.now += 0.15
        values = iter([frame(), frame(), frame(2, True)])
        self.api.update(request=lambda path: next(values))
        self.api["get"](ready=True)
        self.assertEqual(self.sleeps, [0.09, 0.09])

    def test_transition_and_immediate_read_keep_original_behavior(self):
        empty = frame()
        empty["frame"]["options"] = []
        values = iter([empty, empty, frame(), frame(2, True)])
        self.api.update(request=lambda path: next(values))
        self.api["get"](ready=True)
        self.assertEqual(self.sleeps, [0.09] * 3)
        self.api.update(request=lambda path: empty)
        self.assertIs(self.api["get"](ready=False), empty)
        self.assertEqual(self.sleeps, [0.09] * 3)

    def test_timeout_stays_unready(self):
        self.api.update(request=lambda path: frame())
        self.assertFalse(self.api["get"](ready=True)["control"]["ready"])
        self.assertEqual(len(self.sleeps), 70)
        self.assertEqual(self.saved, [])

    def test_early_read_still_waits_for_a_flashing_counter(self):
        self.apply(frame(ready=True), "completed")
        flash = frame(2, ready=True)
        flash["control"]["counter_flashing"] = True
        settled = frame(3, ready=True)
        values = iter([frame(2), flash, flash, settled])
        self.api.update(request=lambda path: next(values))
        self.assertIs(self.api["get"](ready=True), settled)
        self.assertEqual(self.sleeps, [0.08, 0.09, 0.09])
        self.assertEqual(self.saved, [settled])
        self.assertEqual(self.requests, ["/arm", "/action"])
