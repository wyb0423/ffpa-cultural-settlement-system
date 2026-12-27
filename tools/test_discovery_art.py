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
        pattern = r"(?m)^\s*event_image = \{ [^{}]+ \}$"
        reports = "events/ffcs_landmark_reports.txt"
        old, new = original.pop(reports), illustrated.pop(reports)
        self.assertEqual(new.count("event_image = { texture ="), 20)
        self.assertEqual(re.sub(pattern, "", old), re.sub(pattern, "", new))
        self.assertEqual(original, illustrated)
        self.assertEqual(re.sub(pattern, "", before), re.sub(pattern, "", after))
        self.assertEqual(after.count("event_image = { texture ="), 42)
        self.assertEqual(after.count("event_image = { video ="), 8)
        self.assertEqual(after.count("option = {"), 128)
        self.assertIn('video = "middleeast_engineer_blueprint"', after)
        self.assertIn('ffcs_scene_arctic_seed_vault_event.dds', after)
        self.assertIn('ffcs_scene_valley_frost_event.dds', after)

    def test_crop_compensates_for_preview_frame(self):
        # Reference frames in the bilingual preview, not fixed game window sizes.
        for number, scene in load_scenes().items():
            with self.subTest(discovery=number):
                x, y, right, bottom = scene.box
                frame = 1.78 if number == 12 or number >= 101 else 1.54
                stretch = frame * (bottom - y) / (right - x)
                self.assertAlmostEqual(stretch, 1, delta=0.0013)

    def test_explicit_height_and_legacy_crop(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = Path("tools/ffcs_art_crops.json")
            (root / config.parent).mkdir()
            rows = json.loads((ROOT / config).read_text())
            rows["7"]["event"] = {"x": 260, "y": 0, "w": 2040}
            rows["9"]["event"] = {"x": 296, "y": 84, "w": 2264, "h": 1272}
            (root / config).write_text(json.dumps(rows))
            scenes = load_scenes(root)
            self.assertEqual(scenes[7].box, (260, 0, 2300, 1440))
            self.assertEqual(scenes[9].box, (296, 84, 2560, 1356))

    def test_bad_crop_and_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = Path("tools/ffcs_art_crops.json")
            (root / config.parent).mkdir()
            for change in ({"wide": True}, {"scene": "ffcs_scene_valley_frost"},
                           {"event": {"x": 521, "y": 0, "w": 2040}},
                           {"event": {"x": 1, "y": 0, "w": 2560, "h": 1440}},
                           {"event": {"x": 0, "y": 1, "w": 2218, "h": 1440}},
                           {"event": {"x": 0, "y": 0, "w": 1699, "h": 1200}},
                           {"event": {"x": 0, "y": 0, "w": 2040, "h": 1199}},
                           {"event": {"x": 0, "y": 0, "w": 2040, "h": 1300.5}}):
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
