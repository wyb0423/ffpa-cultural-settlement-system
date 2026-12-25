from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from check_colonial_law_stack import ACTIONS, EVENTS, effective_files
from validate_mod import EXPLOITATION, GUARD_FILE, guard_errors, script_tokens


class ColonialPolicyTests(unittest.TestCase):
    def test_only_gates_can_change(self):
        path = Path(__file__).resolve().parents[1] / GUARD_FILE
        source = path.read_text(encoding="utf-8-sig")
        before = source.split("is_visible")[0] + "can_enact = { always = yes } }"
        baseline = script_tokens(before)
        self.assertFalse(guard_errors(script_tokens(source), baseline))
        for mutation in (
            source.replace("REPLACE:" + EXPLOITATION, EXPLOITATION),
            source.replace("can_enact =", "can_enact = { always = yes } can_enact ="),
            source.replace("can_impose =", "can_impose ?="),
            source.replace("always = no", "always = yes", 1),
            source.replace("value = 0", "value = 1", 1),
            source.replace("progressiveness = -25", "progressiveness = 25"),
        ):
            with self.subTest(source=mutation):
                self.assertTrue(guard_errors(script_tokens(mutation), baseline))

    def test_same_path_and_replace_paths(self):
        with TemporaryDirectory() as tmp:
            base, flavor, mask = [Path(tmp) / name for name in ("base", "flavor", "mask")]
            for path in (base / EVENTS, base / ACTIONS, flavor / EVENTS):
                path.parent.mkdir(parents=True)
                path.touch()
            stack = [("compat", [], base), ("flavor", [], flavor)]
            self.assertEqual(effective_files(stack)[EVENTS], ("flavor", flavor / EVENTS))
            self.assertEqual(effective_files(stack[:1])[EVENTS], ("compat", base / EVENTS))
            self.assertEqual(effective_files(stack + [("mask", ["events/"], mask)]),
                             {ACTIONS: ("compat", base / ACTIONS)})
