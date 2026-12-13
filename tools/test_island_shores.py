import tempfile
import unittest
from pathlib import Path

from PIL import Image

from generate_province_phases import StateRegion, island_shores, land_and_coast, render_outputs
from validate_mod import island_dispatch_errors, island_seed_candidates


class IslandShoreTests(unittest.TestCase):
    def test_global_components_before_straits(self):
        # 1-2-3 crosses a region boundary to a port. 5 is inland on 4-5-6.
        borders = {1: {2}, 2: {1, 3}, 3: {2}, 4: {5}, 5: {4, 6}, 6: {5}, 7: set(), 8: set()}
        coast = {1, 2, 3, 4, 6, 7}
        self.assertEqual(island_shores(borders, coast, {3}), [(4, 6), (7,)])

    def test_lake_does_not_create_a_landing(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "provinces.png"
            config = image.with_name("default.map")
            config.write_text("sea_starts = { x000003 }\nlakes = { x000004 }")
            pixels = Image.new("RGB", (5, 1))
            pixels.putdata([(0, 0, v) for v in (3, 1, 4, 2, 4)])
            pixels.save(image)
            graph, coast = land_and_coast(image, {1, 2}, config)
            self.assertEqual(island_shores(graph, coast, set()), [(1,)])

    def test_archipelago_dispatch(self):
        # The small island is joined by a strait. The regional port is on separate land.
        region = StateRegion("STATE_TEST", (1, 2, 3, 4, 5), 4)
        land = {1: set(), 2: {3}, 3: {2}, 4: {5}, 5: {4}}
        graph = {**land, 1: {2}, 2: {1, 3}}
        shores = island_shores(land, set(land), {4})
        triggers, effects, counts = render_outputs([region], land, graph, shores)
        candidates = island_seed_candidates(triggers)
        self.assertEqual(candidates, {("STATE_TEST", f"{v:06X}") for v in (1, 2, 3)})
        self.assertEqual(counts["island_seed_candidate_count"], 3)
        self.assertEqual(island_dispatch_errors(triggers, effects, candidates), [])
        dispatch = effects.split("ffcs_generated_take_island_seed_v2 = {")[1]
        self.assertLess(dispatch.index("p:x000002.state"), dispatch.index("p:x000001.state"))
        # Reject an independent second draw, an unbound state, or a different transfer.
        for old, new in (("else_if", "if"), ("$STATE$", "root"), ("provinces = { x000002", "provinces = { x000004")):
            broken = effects.replace(dispatch, dispatch.replace(old, new, 1))
            self.assertTrue(island_dispatch_errors(triggers, broken, candidates))


if __name__ == "__main__":
    unittest.main()
