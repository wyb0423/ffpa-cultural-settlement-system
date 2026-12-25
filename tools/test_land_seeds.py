import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from generate_province_phases import StateRegion, render_outputs
from validate_mod import validate_generated


class LandSeedTests(unittest.TestCase):
    def setUp(self):
        # B is another legal seed in A's state. C only borders land across
        # the state boundary, D only has a strait and E is a separate shore.
        a, b, c, d, e = 0x0AE57A, 0x0D3025, 0x0E8BCC, 0x3040A0, 0x30C021
        regions = [StateRegion("STATE_ABRUZZO", (a, b, d), a), StateRegion("STATE_TEST", (c, e), None)]
        pixel = {a: {b}, b: {a, c}, c: {b}, d: set(), e: set()}
        graph = {**pixel, d: {b}, b: {a, c, d}}
        self.triggers, self.effects, counts = render_outputs(regions, pixel, graph, [(e,)])
        self.manifest = {
            **counts, "generator_schema": 10, "strait_adjacency_edge_count": 1,
            "adjacencies_input_sha256": "fixture", "selection_mode": "anchored_nearest_land_layer_1_3_9",
            "province_count": 5, "transfer_branch_count": 6,
            "states": {r.name: {"province_count": len(r.provinces)} for r in regions},
        }

    def validate(self, effects):
        # Refresh both hashes so a stale manifest cannot make a negative test pass.
        manifest = dict(self.manifest,
                        trigger_output_sha256=hashlib.sha256(self.triggers.encode()).hexdigest(),
                        effect_output_sha256=hashlib.sha256(effects.encode()).hexdigest())
        errors = []
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for path, data in (
                ("common/scripted_effects/ffcs_generated_province_phases.txt", effects),
                ("common/scripted_triggers/ffcs_generated_province_routes.txt", self.triggers),
                ("tools/generated_phase_manifest.json", json.dumps(manifest)),
            ):
                (root / path).parent.mkdir(parents=True)
                (root / path).write_text(data, encoding="utf-8")
            validate_generated(root, "", errors)
        return errors

    def test_cross_border_and_strait_transfers(self):
        self.assertEqual(self.validate(self.effects), [])

    def test_reject_mismatched_seed_chain(self):
        transfer = "ffcs_generated_transfer_selected_v4 = {\n\tif = {\n\t\tlimit = { state_region = s:"
        for old, new, diagnostic in (
            ("ffcs_rc value = p:x0AE57A", "ffcs_rc value = p:x0D3025", "ffcs_rc"),
            ("ffcs_ro ?= p:x0AE57A", "ffcs_ro ?= p:x0D3025", "ffcs_rc"),
            ("ffcs_rs ?= p:x0D3025", "ffcs_rs ?= p:x0E8BCC", "neighbours"),
            ("ffcs_rs value = $COUNTRY$", "ffcs_rs value = $TARGET$", "draw state"),
            ("s:STATE_ABRUZZO exists", "s:STATE_TEST exists", "eligibility"),
            (transfer + "STATE_ABRUZZO", transfer + "STATE_OTHER", "same state"),
            ("ffcs_tx = { X = x0AE57A", "ffcs_tx = { X = x0D3025", "duplicate transfer"),
            ("value = scope:ffcs_seed_pick", "value = p:x0D3025", "anchor"),
            ("SELECTED = scope:ffcs_seed_pick", "SELECTED = p:x0D3025", "anchor"),
            ("ffcs_transfer_budget_v2 add = -1", "ffcs_transfer_budget_v2 add = -2", "transfer helper"),
            ("provinces = { $X$ }", "provinces = { x0D3025 }", "transfer helper"),
        ):
            with self.subTest(change=new):
                self.assertIn(old, self.effects)
                errors = self.validate(self.effects.replace(old, new, 1))
                self.assertTrue(any(diagnostic in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
