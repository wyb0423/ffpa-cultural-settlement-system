import tempfile
import unittest
from pathlib import Path

from PIL import Image

from generate_province_phases import island_shores, land_and_coast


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


if __name__ == "__main__":
    unittest.main()
