"""Exercise the event bindings and reject bad art without modifying installed textures."""
import json
from pathlib import Path
import re
import tempfile
import unittest

from discovery_art import ROOT, PICTURE_DIR, check_dds, load_scenes
from generate_discoveries import outputs
from validate_mod import validate_discovery_art


class DiscoveryArtTests(unittest.TestCase):
    def test_only_media_changes(self):
        events = "events/ffcs_discoveries.txt"
        original, illustrated = outputs({}), outputs()
        before, after = original.pop(events), illustrated.pop(events)
        self.assertEqual(original, illustrated)
        pattern = r"(?m)^\s*event_image = \{ [^{}]+ \}$"
        self.assertEqual(re.sub(pattern, "", before), re.sub(pattern, "", after))
        self.assertEqual(after.count("event_image = { texture ="), 34)
        self.assertEqual(after.count("event_image = { video ="), 8)
        self.assertEqual(after.count("option = {"), 104)
        self.assertIn('video = "middleeast_engineer_blueprint"', after)
        self.assertIn('ffcs_scene_arctic_seed_vault_event.dds', after)
        self.assertIn('ffcs_scene_valley_frost_event.dds', after)

    def test_bad_crop_and_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = Path("tools/ffcs_art_crops.json")
            (root / config.parent).mkdir()
            for change in ({"wide": True}, {"scene": "ffcs_scene_valley_frost"},
                           {"event": {"x": 521, "y": 0, "w": 2040}}):
                with self.subTest(change=change):
                    rows = json.loads((ROOT / config).read_text())
                    rows["7"].update(change)
                    (root / config).write_text(json.dumps(rows))
                    with self.assertRaises(ValueError):
                        load_scenes(root)

    def test_corrupt_dds(self):
        data = (ROOT / load_scenes()[7].texture).read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.dds"
            for field, offset in (("width", 16), ("mip count", 28), ("FourCC", 84)):
                with self.subTest(field=field):
                    altered = bytearray(data)
                    altered[offset] ^= 1
                    path.write_bytes(altered)
                    with self.assertRaises(ValueError):
                        check_dds(path)
            path.write_bytes(data[:-16])
            with self.assertRaises(ValueError):
                check_dds(path)

    def test_wrong_event_missing_and_orphan(self):
        scenes = load_scenes()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / PICTURE_DIR).mkdir(parents=True)
            # Sparse copies suffice for header and length validation.
            for scene in scenes.values():
                src = ROOT / scene.texture
                with src.open("rb") as source, (root / scene.texture).open("wb") as dest:
                    dest.write(source.read(128))
                    dest.truncate(src.stat().st_size)
            events = root / "events.txt"
            script = outputs()["events/ffcs_discoveries.txt"]
            events.write_text(script)
            errors = []
            validate_discovery_art(root, events, scenes, errors)
            self.assertEqual(errors, [])
            events.write_text(script.replace(scenes[13].texture, scenes[108].texture))
            (root / scenes[7].texture).rename(root / PICTURE_DIR / "unused_wide.dds")
            validate_discovery_art(root, events, scenes, errors)
            for message in ("ffcs_discovery.13:", "reference count 2", "unused_wide.dds", "missing discovery texture"):
                self.assertTrue(any(message in error for error in errors), errors)
