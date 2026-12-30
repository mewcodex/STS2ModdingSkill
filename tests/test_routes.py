"""Offline checks for public map summaries. No destination is selected."""
from copy import deepcopy
import unittest

from test_quick import brief, capture, option, state


def node(row, col, kind, *children):
    return dict(row=row, col=col, type=kind,
                children=[dict(row=row+1, col=c) for c in children])


def fork():
    view = state()
    rows = [
        [node(6, 1, "RestSite", 0, 2)],
        [node(7, 0, "Monster", 0), node(7, 2, "Elite", 2)],
        [node(8, 0, "Treasure", 0), node(8, 2, "Treasure", 1, 2)],
        [node(9, 0, "Elite", 0), node(9, 1, "Unknown", 1), node(9, 2, "Elite", 2)],
        [node(10, 0, "RestSite", 1), node(10, 1, "Shop", 1), node(10, 2, "RestSite", 1)],
        [node(11, 1, "Boss")],
    ]
    rows[1][0]["marked"] = True
    # Deliberately reverse menu order and include a non-map choice.
    view["frame"].update(screen="MAP", options=[option("select_map_node", row=7, col=2),
                                                 option("other"), option("select_map_node", row=7, col=0)])
    view["frame"]["raw"] = dict(context=dict(act=2, floor=7), player=dict(hp=43),
                                choices=deepcopy(rows[1]), map=dict(rows=rows, current_coord=dict(row=6, col=1)))
    return view


class Routes(unittest.TestCase):
    def test_one_real_path_per_menu_in_both_displays(self):
        view = fork()
        before = deepcopy(view)
        for lean in (False, True):
            out = capture(lambda: brief.overview(view, dense=True, lean=lean))
            # Right can reach a fire only by fighting a second elite.
            self.assertIn("0=1精0火 精宝?店boss", out)
            self.assertIn("2=1精1火 怪宝精火F11", out)
            self.assertIn("2=7,0Monster*", out)
        self.assertIn("0=1精0火 7,2精→8,2宝→9,1?→10,1店→11,1boss", capture(brief.inspect, view, "map"))
        self.assertEqual(view, before)

    def test_secondary_preference_and_floor_guard(self):
        view = fork()
        raw = view["frame"]["raw"]
        raw["map"]["rows"][3][2]["type"] = "Unknown"
        raw["context"]["floor"] = 21
        self.assertIn("0=1精1火 精宝?火行10", brief.route_examples(view["frame"]))

    def test_mismatched_choices_do_not_override_the_current_menu(self):
        view = fork()
        view["frame"]["raw"]["choices"][0]["type"] = "Unknown"
        out = capture(brief.overview, view)
        self.assertNotIn("到boss示例", out)
        self.assertIn("2=7,0Unknown*", out)

    def test_single_choice_and_no_fire_until_first_boss(self):
        view = fork()
        frame = view["frame"]
        frame["options"] = frame["options"][:1]
        boss = frame["raw"]["map"]["rows"][-1][0]
        boss["children"] = [dict(row=12, col=1)]
        frame["raw"]["map"]["rows"].extend([[node(12, 1, "RestSite", 1)], [node(13, 1, "Boss")]])
        self.assertEqual(brief.route_examples(frame), "")
        self.assertIn("0=1精0火", capture(brief.inspect, view, "map"))

    def test_dangling_cycles_duplicates_and_unsupported_branches_fail_closed(self):
        for damage in ("missing", "cycle", "duplicate", "modded", "empty", "no_boss"):
            frame = fork()["frame"]
            rows = frame["raw"]["map"]["rows"]
            if damage == "missing":
                rows[2][1]["children"].append(dict(row=9, col=9))
            elif damage == "cycle":
                rows[2][1]["children"].append(dict(row=7, col=2))
            elif damage == "duplicate":
                rows[3].append(deepcopy(rows[3][1]))
            elif damage == "modded":
                rows[3][2]["type"] = "Custom"
            elif damage == "empty":
                rows.clear()
            else:
                rows.pop()
            self.assertEqual(brief.route_examples(frame), "", damage)
