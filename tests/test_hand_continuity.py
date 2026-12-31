"""Offline test. Pass --native to consume real .NET guard and continuity results."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from test_chains import menus, option, run
from test_continuations import drawn, play
from test_flow import Script, raw
from test_relay_efficiency import retained


def fixture():
    a, b, c = drawn()
    for obs in (a, b, c):
        obs["control"].update(combat="battle", hand_step=None)
    hand = raw(b)["hand"]
    hand.insert(1, hand.pop())
    for i, card in enumerate(hand):
        card["index"] = i
    menus(b, option("play_card", card_index=2), option("play_card", card_index=1, target_index=0),
          option("end_turn"))
    return a, b, c


PROOF = dict(retained_from=1, hand_step=dict(from_revision=1, kept_slots=[0,2]),
             changed=dict(from_revision=1, kept_slots=None))


class Continuity(unittest.TestCase):
    def test_guard_to_console(self):
        for lean in (False, True):
            p, a, b = retained()
            a["control"]["retained_from"] = PROOF["retained_from"]
            api = Script(p, a, b)
            _, text = play(api, lean, "f c0 stay0@0")
            self.assertEqual(len(api.calls), 2, text)
            for tail, slot in (("3?h2.cost=1", 2), ("find:新牌+@0?cost=1", 1)):
                a, b, c = fixture()
                b["control"]["hand_step"] = PROOF["hand_step"]
                api = Script(a, b, c)
                _, text = play(api, lean, "f 1 " + tail)
                self.assertEqual(len(api.calls), 2, text)
                self.assertEqual(api.calls[1]["args"]["card_index"], slot)

    def test_original_even_if_same_name_inserted(self):
        a, b, c = fixture()
        raw(b)["hand"][1] = dict(raw(b)["hand"][2], index=1)
        menus(b, option("play_card", card_index=1), option("play_card", card_index=2), option("end_turn"))
        b["control"]["hand_step"] = PROOF["hand_step"]
        api = Script(a, b, c)
        self.assertEqual(run(api,"f 1 3"), "completed")
        self.assertEqual(api.calls[1]["args"]["card_index"], 2)

    def test_missing_or_changed_proof_stops(self):
        for invalid in [None, {}, PROOF["changed"], dict(from_revision=2,kept_slots=[0,2]),
                        *[dict(from_revision=1, kept_slots=x) for x in
                          ([], [0,0], [0,1], [2,0], [0,3], [False,2], [0,"2"], [-1,2], [0,1,2])]]:
            a, b, c = fixture()
            b["control"]["hand_step"] = invalid
            api = Script(a, b, c)
            self.assertIn("已提交1/2", run(api, "f 1 3"), invalid)
            self.assertEqual(len(api.calls), 1)

    def test_proof_never_overrides_checks(self):
        for mode in ("combat", "burn", "curse", "cost", "slot", "face", "intent", "pending", "forgo"):
            a, b, c = fixture()
            b["control"]["hand_step"] = deepcopy(PROOF["hand_step"])
            h = raw(b)["hand"]
            if mode == "combat": b["control"]["combat"] = "other"
            if mode == "burn": h[1]["id"] = "CARD.BURN"
            if mode == "curse": h[1]["affliction"] = "AFFLICTION.BOUND"
            if mode == "cost": h[2]["cost"] = 0
            if mode == "slot": h[1]["index"] = 2
            if mode == "face": h[0]["upgraded"] = True
            if mode == "intent": raw(b)["enemies"][0]["intent_hidden"] = True
            api = Script(a, b, c, pending=(1,) if mode == "pending" else ())
            run(api, "f 1 e!" if mode == "forgo" else "f 1 3")
            self.assertEqual(len(api.calls), 1, mode)


if __name__ == "__main__":
    if "--native" in sys.argv:
        sys.argv.remove("--native")
        project = Path(__file__).resolve().parent / "HandContinuity"
        data = subprocess.check_output(["dotnet", "run", "--project", str(project), "-c", "Release",
                                        "-p:NuGetAudit=false"])
        PROOF = json.loads(data.splitlines()[-1])
    unittest.main()
