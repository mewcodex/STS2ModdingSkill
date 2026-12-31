"""Offline cost calibration and public map boundaries."""
from pathlib import Path
import sys
import unittest
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"client"), str(ROOT/"STS2-ActRelay")]
import lean


class Forecast(unittest.TestCase):
    def test_public_routes_and_horizons(self):
        def node(row, col, kind, *children):
            return dict(row=row, col=col, type=kind, children=[dict(row=row+1,col=x) for x in children])
        first = node(6, 1, "Treasure", 1, 2)
        bosses = [node(8, 1, "Boss"), node(9, 1, "Boss")]
        rows = [[first], [node(7, 1, "RestSite", 1), node(7, 2, "Elite", 1),
                          node(7, 3, "Unknown", 5)]]
        raw = dict(context=dict(act=3, bosses=bosses), choices=[first], map=dict(rows=rows))
        frame = dict(raw=raw)
        self.assertEqual(lean.horizon(frame, lean.PRIOR, True), (6, 22, 68))
        self.assertEqual(lean.horizon(frame, lean.PRIOR, False), (74, 90, 0))
        first["children"].append(dict(row=7,col=3))
        self.assertFalse(lean.advice(ROOT/"missing", 0, frame, True, True, False)[1])
        with self.assertRaises(KeyError):
            lean.horizon(frame, lean.PRIOR, True)
        raw["choices"] = bosses[:1]
        self.assertEqual(lean.horizon(frame, lean.PRIOR, True), (68, 68, 0))

    def test_earlier_boss_only_changes_pace(self):
        rows = [dict(command="0",room=[1,17,"Boss"])]*20
        rates = lean.pace(rows + [dict(command="keep",room=[3,7,"Monster"])]*100, 3)
        self.assertTrue(20 < rates["Boss"] < 34)
        self.assertEqual(rates["Monster"], 14)
        self.assertEqual(rates["Unknown"], 6)

    def test_offset_excludes_previous_segment_and_poll(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/"log"
            log.write_bytes(b'{"command":"0","display":"past"}\n')
            offset = log.stat().st_size
            with log.open("ab") as stream:
                stream.write(b'{"command":".","display":"wait"}\n{"command":"1","display":"ok"}\n')
            self.assertEqual(lean.usage(log, offset), (41.25, 1))
            log.write_bytes(b'{')
            self.assertEqual(lean.usage(log, 0), (0, 0))

    def test_keep_vs_new_leg(self):
        text, strong = lean.estimate(19800, True, (49,61,56), True)
        self.assertIn("22次调用回本", text)
        self.assertTrue(strong)
        self.assertTrue(lean.estimate(30500, True, (56,56,0))[1])
        text, strong = lean.estimate(10500, True, (56,56,0))
        self.assertFalse(strong)
        self.assertNotIn("later", text)
        self.assertIn("later", lean.estimate(19800, True, (16,27,56), True)[0])
        self.assertIn("keep", lean.estimate(19800, False, (16,27,56), True)[0])
        self.assertFalse(lean.estimate(19800, True)[1])
