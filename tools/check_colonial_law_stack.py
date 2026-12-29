"""Resolve the four colonial law grants across the supported Core, FFCS, Flavor and Setting combinations."""

import argparse
from collections import Counter
from functools import lru_cache
from itertools import product
import json
from pathlib import Path

from validate_mod import (EXPLOITATION, GRANT, GUARD_FILE, REDIRECT_FILE, assignments,
                          find_token_sequence, guard_errors, script_tokens)


COMPAT = "com.wyb.2050-firefall-v115-compat"
CORE = "com.wyb.2050-firefall-core-balance"
FFCS = "com.wyb.ffpa-cultural-settlement-system"
FLAVOR = "com.wyb.2050-firefall-personal-adapter"
SETTING = "com.wyb.ffpa-techres-firefall-setting-adapter"
FIREFALL = "alter_time_2050_fire_falls"
TOGGLES = (CORE, FFCS, FLAVOR, SETTING)
REQUIRED = {FFCS: {CORE}, FLAVOR: {CORE, SETTING}}
EVENTS = "events/colonial_administration_events.txt"
ACTIONS = "common/on_actions/00_code_on_actions.txt"
DEFAULT = "common/scripted_effects/firefall_compat_colonial_law.txt"
EVENT = "colonial_administration_events.1"
INDUSTRY = "firefall_event_colonial_industry"
CALLBACK = "on_country_released_as_company_subject"
RESETTLEMENT = "law_colonial_resettlement"
CALL = [GRANT, "=", "yes"]
DIRECT = ["activate_law", "=", "law_type:" + EXPLOITATION]


def layers(game, load_order):
    yield "game", [], game
    seen = set()
    for mod in json.loads(load_order.read_text(encoding="utf-8-sig"))["enabledMods"]:
        path = Path(mod["path"]).resolve()
        meta = json.loads((path / ".metadata/metadata.json").read_text(encoding="utf-8-sig"))
        name = meta.get("id") or path.name
        assert name not in seen, f"Duplicate mod ID: {name}"
        if name == COMPAT:
            assert meta["version"].startswith("1.1."), "Update the compatibility pack and its consumers"
        if name in TOGGLES:
            deps = {r["id"]: r["version"] for r in meta["relationships"] if r["rel_type"] == "dependency"}
            if name != CORE:
                assert deps.get(COMPAT) == "1.1.*", (name, deps)
            assert set(TOGGLES).intersection(deps) == REQUIRED.get(name, set()), (name, deps)
        seen.add(name)
        yield name, meta.get("game_custom_data", {}).get("replace_paths", []), path


@lru_cache(None)
def index(root):
    return {path.relative_to(root).as_posix(): path for folder in ("common", "events")
            for path in (root / folder).rglob("*.txt")}


def effective_files(stack):
    files = {}
    for name, masks, root in stack:
        for mask in masks:
            files = {rel: f for rel, f in files.items() if not rel.startswith(mask.rstrip("/") + "/")}
        files.update({rel: (name, path) for rel, path in index(root).items()})
    return files


@lru_cache(None)
def relevant(path):
    data = path.read_bytes()
    if (GRANT.encode() in data or EVENT.encode() in data or CALLBACK.encode() in data or INDUSTRY.encode() in data
            or (EXPLOITATION.encode() in data and (b"activate_law" in data or path.parent.name == "laws"))):
        return script_tokens(data.decode("utf-8-sig"))
    return []


def values(block, key):
    return [v for k, op, v in assignments(block[1:-1]) if k == key and op == "="]


def one(block, key):
    matches = values(block, key)
    assert len(matches) == 1, (key, len(matches))
    return matches[0]


def check_calls(event, release, game):
    # The industrialist platform hook stays separate from the law grant.
    def law_commands(block):
        return [(k, op, v) for k, op, v in assignments(block[1:-1]) if k in (GRANT, "activate_law")]

    def target(body, letter):
        option, = [o for o in values(body, "option") if one(o, "name") == [EVENT + "." + letter]]
        return one(one(option, "custom_tooltip"), "scope:newly_formed_colonial_nation_scope")

    vanilla = one(["{", *relevant(game / EVENTS), "}"], EVENT)
    for letter in "abce":
        expected = [(GRANT, "=", ["yes"]) if k == "activate_law" and v == DIRECT[2:] else (k, op, v)
                    for k, op, v in law_commands(target(vanilla, letter))]
        assert law_commands(target(event, letter)) == expected, (EVENT, letter)
        assert expected.count((GRANT, "=", ["yes"])) == (letter != "c"), letter
        if letter == "c":
            assert expected.count(("activate_law", "=", ["law_type:" + RESETTLEMENT])) == 1
    # The release grant is a direct child of effect. Do not move it into scope:target.
    original = one(["{", *relevant(game / ACTIONS), "}"], CALLBACK)
    pos, = find_token_sequence(original, DIRECT)
    assert release == original[:pos] + CALL + original[pos + len(DIRECT):], CALLBACK
    assert one(one(release, "effect"), GRANT) == ["yes"]


def check(stack, flags, *, supported):
    core, enabled, flavor, setting = flags
    files = effective_files(stack)
    assert files[EVENTS][0] == COMPAT, files[EVENTS]
    assert files[ACTIONS][0] == (SETTING if setting else COMPAT), files[ACTIONS]
    assert files[DEFAULT][0] == COMPAT
    definitions = {k: [] for k in (EXPLOITATION, GRANT, INDUSTRY, EVENT, CALLBACK)}
    calls, direct = Counter(), Counter()
    for rel, (name, path) in sorted(files.items()):
        tokens = relevant(path)
        if not tokens:
            continue
        calls[rel] += len(find_token_sequence(tokens, CALL))
        direct[rel] += len(find_token_sequence(tokens, DIRECT))
        if rel.startswith(("common/laws/", "common/scripted_effects/", "events/", "common/on_actions/")):
            for key, op, block in assignments(tokens):
                plain = key.split(":")[-1]
                if plain in definitions and block[0] == "{":
                    assert op == "=", (path, key)
                    definitions[plain].append((name, rel, key, block))
    assert +calls == Counter({EVENTS: 3, ACTIONS: 1}), +calls
    assert +direct == Counter({DEFAULT: 1}), +direct
    effects = definitions[GRANT]
    expected = [(COMPAT, DEFAULT, GRANT, ["{", *DIRECT, "}"])]
    if enabled:
        expected.append((FFCS, REDIRECT_FILE, "REPLACE:" + GRANT,
                         ["{", "activate_law", "=", "law_type:" + RESETTLEMENT, "}"]))
    assert effects == expected, effects

    # Resolve same-path Firefall over Tech & Res before checking the final REPLACE.
    laws = definitions[EXPLOITATION]
    upstream = next(i for i, (name, _, _, _) in enumerate(laws) if name == FIREFALL)
    expected = [(FIREFALL, "REPLACE:" + EXPLOITATION)]
    if enabled:
        expected.append((FFCS, "REPLACE:" + EXPLOITATION))
    assert [(n, k) for n, _, k, _ in laws[upstream:]] == expected, [(n, k) for n, _, k, _ in laws]
    assert laws[0][0] == "game" and laws[0][2] == EXPLOITATION
    assert all(name == "kai.kuromi" and k == "INJECT:" + EXPLOITATION
               for name, _, k, _ in laws[1:upstream]), "Review extra law injections"
    if enabled:
        assert laws[-1][1] == GUARD_FILE
        errors = guard_errors([laws[-1][2], "=", *laws[-1][3]], [EXPLOITATION, "=", *laws[upstream][3]])
        assert not errors, errors
    (_, rel, key, event), = definitions[EVENT]
    assert (rel, key) == (EVENTS, EVENT)
    assert len(find_token_sequence(event, [INDUSTRY, "=", "yes",
                                           "firefall_event_after_colonial_industry", "=", "yes"])) == 3
    industry = [(mod, key) for mod, _, key, _ in definitions[INDUSTRY]]
    expected = [(COMPAT, INDUSTRY)]
    if flavor:
        expected.append((FLAVOR, "REPLACE:" + INDUSTRY))
    assert industry == expected, industry
    # Tech & Res and Real Resources append on_actions without a second effect.
    releases = [(rel, k, v) for _, rel, k, v in definitions[CALLBACK] if values(v, "effect")]
    (rel, key, release), = releases
    assert (rel, key) == (ACTIONS, CALLBACK)
    check_calls(event, release, stack[0][2])
    granted = effects[-1][3][3]
    label = "supported" if supported else "file resolution only"
    print(f"PASS [{label}] Core={int(core)} FFCS={int(enabled)} Flavor={int(flavor)} Setting={int(setting)} "
          f"({len(stack)-1} mods): {laws[-1][0]}, 4 x {granted}, c unchanged")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--load-order", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to enable checks")
    full = list(layers(args.game_root.resolve(), args.load_order))
    ids = [name for name, _, _ in full]
    assert ids.index(FIREFALL) < ids.index(COMPAT) < ids.index(CORE) < ids.index(FFCS)
    assert all(ids.index(COMPAT) < ids.index(name) for name in TOGGLES)
    assert full[ids.index(FFCS)][2] == Path(__file__).resolve().parents[1]
    assert ids.index(CORE) < ids.index(FLAVOR)
    checked = rejected = 0
    for flags in product((False, True), repeat=len(TOGGLES)):
        core, ffcs, flavor, setting = flags
        if ffcs and not core:  # FFCS requires Core's AI scores and environmental scripts.
            continue
        disabled = {name for name, active in zip(TOGGLES, flags) if not active}
        missing = {dep for name in REQUIRED.keys() - disabled for dep in REQUIRED[name] & disabled}
        assert bool(missing) == (flavor and not (core and setting)), (flags, missing)
        # Keep testing all twelve file overlays even where Flavor cannot run.
        check([layer for layer in full if layer[0] not in disabled], flags, supported=not missing)
        if missing:
            rejected += 1
        else:
            checked += 1
    assert (checked, rejected) == (8, 4)
    print("PASS 8 supported stacks and 4 excluded Flavor stacks missing Core or Setting")


if __name__ == "__main__":
    main()
