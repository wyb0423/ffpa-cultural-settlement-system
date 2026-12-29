"""Keep discovery captions, gated alternatives and the read-only reports in sync."""
import re
import unittest

from check_discoveries import BRIEFINGS, Game, ROOT, entries, mapping, options
from validate_mod import valid_discovery_markup


class DiscoveryPresentationTests(unittest.TestCase):
    def test_highlight_is_a_single_term(self):
        key = "ffcs_discovery.1.d"
        self.assertTrue(valid_discovery_markup(key, "转运站里发现了#O 铜缆#!。"))
        for invalid in ("铜缆", "#O 铜缆", "#O [Scope.GetName]#!", "#O 铜缆。#!",
                        "#O 铜缆#!和#O 吊车#!", r"\n#O 铜缆#!", "#P 铜缆#!"):
            with self.subTest(invalid=invalid):
                self.assertFalse(valid_discovery_markup(key, invalid))

    def test_gate_hints_match_actual_thresholds(self):
        for number, field, threshold, label in ((1, "gold_reserves", 60000, 4),
                                                 (8, "bureaucracy", 150, 150),
                                                 (4, "authority", 120, 120)):
            game = Game()
            game.ordinary(number)
            game.scopes = game.offers[0][2]
            option = options(f"ffcs_discovery.{number}")[2]
            gate = mapping(option)["trigger"]
            tip = next(v for k, _, v in entries(option) if k == "custom_tooltip")
            self.assertEqual(tip, gate[0] + "_tt")
            game.owner[field] = threshold - 1
            self.assertFalse(game.check(game.owner, gate))
            game.owner[field] = threshold
            self.assertTrue(game.check(game.owner, gate))
            game.local_state["owner"] = None
            self.assertFalse(game.check(game.owner, gate))
            if field == "gold_reserves":
                for gdp in (100000, 10000000, 1000000000):
                    game.owner["gdp"] = gdp
                    cost = -game.value(game.owner, "ffcs_lift_cost_v1")
                    self.assertEqual(game.value(game.owner, "ffcs_lift_reserve_v1"), label * cost)
            for lang in ("english", "simp_chinese"):
                path = ROOT / "localization" / lang / f"ffcs_discoveries_l_{lang}.yml"
                row = next(s for s in path.read_text(encoding="utf-8-sig").splitlines()
                           if s.startswith(f" {tip}:"))
                self.assertEqual(re.findall(r"\d+", row.split('"')[1]), [str(label)])

    def test_revisit_shows_status_before_the_original_scene(self):
        for number in range(101, 121):
            key = f"ffcs_landmark_report.{number}"
            event = mapping(BRIEFINGS[key])
            self.assertEqual(event["desc"], "ffcs_record_status")
            self.assertEqual(event["flavor"], key + ".d")
            self.assertEqual(mapping(event["option"]),
                             {"name": "ffcs_acknowledge_record", "default_option": "yes"})
