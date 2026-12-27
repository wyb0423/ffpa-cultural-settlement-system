#!/usr/bin/env python3
"""Replay FFCS discoveries against Core Balance scripts, with native game actions stubbed."""
import argparse
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import sys

from discovery_environment import TIERS

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--core-balance-root", type=Path, default=ROOT.parent / "2050-firefall-core-balance")
args = parser.parse_args()
sys.path.insert(0, str(args.core_balance_root.resolve() / "scripts"))

import environment_replay as env
from pdx_script import entries, mapping, parse

for folder, definitions in (("scripted_effects", env.EFFECTS), ("scripted_triggers", env.TRIGGERS),
                            ("script_values", env.VALUES)):
    for path in (ROOT / "common" / folder).glob("ffcs_discovery*.txt"):
        definitions.update(mapping(parse(path)))
EVENTS = mapping(parse(ROOT / "events/ffcs_discoveries.txt"))
PROJECT = mapping(parse(ROOT / "common/scripted_effects/ffcs_settlement_effects.txt"))
ART = {key for p in (ROOT / "common/static_modifiers").glob("ffcs*.txt") for key in mapping(parse(p))}
# First ID of each pair of ordinary discoveries. New landmark tiers have no stories yet.
ORDINARY = {
    "nuclear_ruins": 21, "nuclear_fallout": 21, "nuclear_meltdown": 23,
    "petrochem_toxic_severe": 25, "petrochem_toxic": 25,
    "hydro_collapse": 27, "irrigation_decay": 27, "farmland_degradation": 27,
}
WORK = {tier: threshold for tiers in TIERS.values() for tier, threshold in tiers}
CLAIM = "ffcs_landmark_claimed_v1"
PENDING = "ffcs_discovery_pending_v1"
COOLDOWN = "ffcs_discovery_cooldown_v1"


def sponsor(**extra):
    return env.country(gold_reserves=100000, gdp=10000000, country_innovation=100, total_population=3000000,
                       bureaucracy=200, authority=200, has_researchable_technology=True, technology_being_researched="colonization",
                       modifiers=[], money=0, capital=0, points=0, **extra)


def options(event):
    return [v for k, _, v in entries(EVENTS[event]) if k == "option"]


class Game(env.Replay):
    """Use Core's parser, trigger/value evaluation and parameter expansion on both mods."""

    def __init__(self, *tiers, key="STATE_BEIJING", enabled=True):
        super().__init__(enabled)
        self.world["ffpa_env_initialized_v1"] = True
        self.site = env.region()
        self.site["key"] = "s:" + key
        self.owner = sponsor()
        self.local_state = self.hold(self.owner)
        self.scopes = {"scope:ffcs_settlement_sponsor": self.owner}
        self.offers = []
        self.month = 0
        self.draw = None
        self.weights = {}
        self.roll = 0
        for tier in tiers:
            self.run(self.site, ["ffpa_env_begin_stage", "=", ["TIER", "=", tier]])

    def hold(self, owner):
        state = env.holding(self.site, owner)
        state.update(modifiers=[], people=0)
        return state

    def value(self, s, expr):
        if isinstance(expr, str):
            if expr.startswith("scope:"):
                return self.scopes[expr]
            if expr == "owner.total_population":
                return s["owner"]["total_population"]
        return super().value(s, expr)

    def test(self, s, key, op, rhs):
        if key == "owner" and rhs == "root":
            return s["owner"] is self.owner
        if key == "this":
            return s["key"] == rhs
        if key == "exists" and rhs.startswith("scope:"):
            return rhs in self.scopes
        if key.startswith("scope:") and isinstance(rhs, list):
            return self.check(self.scopes[key], rhs)
        if key == "any_primary_culture":
            return True
        if key == "is_researching_technology":
            return s.get("technology_being_researched") == rhs
        if key == "scope:ffcs_crew_culture":
            return self.scopes[key] == rhs
        return super().test(s, key, op, rhs)

    def run(self, s, body):
        for key, v in self.branch(s, body):
            if key.startswith("scope:"):
                self.run(self.scopes[key], v)
            elif key == "save_scope_as":
                self.scopes["scope:" + v] = s
            elif key == "clear_saved_scope":
                del self.scopes["scope:" + v]
            elif key == "save_scope_value_as":
                row = mapping(v)
                self.scopes["scope:" + row["name"]] = self.value(s, row["value"])
            elif key == "trigger_event":
                event = mapping(v)["id"]
                data = mapping(EVENTS[event])
                assert self.check(s, data["trigger"])
                saved = self.scopes.copy()
                self.run(s, data.get("immediate", []))
                self.offers.append((s, event, self.scopes))
                self.scopes = saved
            elif key == "random":
                assert mapping(v)["chance"] == "20"
                if self.roll < 20:
                    self.run(s, v)
            elif key == "random_list":
                choices = {mapping(mapping(row)["ffcs_offer_discovery_v1"])["ID"]: (int(w), row)
                           for w, _, row in entries(v) if self.check(s, mapping(row)["trigger"])}
                assert choices
                self.weights = {int(n): w for n, (w, _) in choices.items()}
                selected = str(self.draw) if self.draw else next(iter(choices))
                self.run(s, choices[selected][1])
            elif key == "set_variable" and isinstance(v, list) and "months" in v:
                data = mapping(v)
                s[data["name"]] = self.month + int(data["months"])
            elif key == "random_primary_culture":
                self.scopes["scope:" + mapping(v)["save_temporary_scope_as"]] = s.get("culture", "cu:han")
            elif key == "add_modifier":
                row = mapping(v)
                assert row["name"] in ART
                s["modifiers"].append((row["name"], self.month, int(row.get("months", 0))))
            elif key == "create_pop":
                row = mapping(v)
                assert row["culture"] == "han" and row["pop_type"] in ("machinists", "engineers", "laborers")
                s["people"] += self.value(s, row["size"])
            elif key == "add_technology_progress":
                row = mapping(v)
                assert s["technology_being_researched"] == row["technology"]
                s["points"] += int(row["progress"])
            elif key in ("add_treasury", "add_investment_pool"):
                s["money" if key == "add_treasury" else "capital"] += self.value(s, v)
            elif key == "hidden_effect":
                self.run(s, v)
            elif key not in ("trigger", "chance", "name", "default_option", "ai_chance", "custom_tooltip"):
                super().run(s, [key, "=", v])

    def ordinary(self, number=None):
        self.draw = number
        self.run(self.local_state, ["ffcs_try_discovery_v1", "=", "yes"])

    def landmark(self, actor=None):
        self.scopes["scope:ffcs_settlement_sponsor"] = actor or self.owner
        self.run(self.site, ["ffcs_try_landmark_v1", "=", "yes"])

    def balances(self):
        return {tier: self.site[f"ffpa_env_{tier}_v1"] for tier in WORK if f"ffpa_env_{tier}_v1" in self.site}

    def finish_stage(self, track, tier):
        self.site[f"ffpa_env_{tier}_v1"] = Decimal(WORK[tier]) - Decimal("0.2")
        self.local_state[f"b:building_ffpa_env_{track}_station"] = env.station(track)
        self.run(self.site, [f"ffpa_env_tick_{track}", "=", "yes"])
        assert tier not in self.balances()

    def choose(self, choice=0):
        self.owner, event, self.scopes = self.offers.pop(0)
        self.run(self.owner, options(event)[choice])
        self.run(self.owner, mapping(EVENTS[event]).get("after", []))
        self.scopes = {"scope:ffcs_settlement_sponsor": self.owner}


def hooks():
    monthly = PROJECT["ffcs_apply_monthly_settlement_progress_v1"]
    complete = PROJECT["ffcs_complete_settlement_project_v1"]
    assert str(PROJECT).count("ffcs_try_landmark_v1") == 2
    assert str(PROJECT).count("ffcs_try_discovery_v1") == 1
    assert str(monthly).index("ffcs_before_discovery_v1") < str(monthly).index("change_variable")
    assert str(monthly).rindex("ffcs_transfer_one_settlement_province_v3") < str(monthly).index("ffcs_try_discovery_v1")
    assert str(monthly).index("add_claim") < str(monthly).index("ffcs_try_landmark_v1")
    assert str(complete).index("set_state_owner") < str(complete).index("ffcs_try_landmark_v1")
    assert "ffcs_complete_settlement_project_v1" in str(PROJECT["ffcs_start_settlement_project_v1"])
    assert "ffcs_complete_settlement_project_v1" in str(PROJECT["ffcs_advance_settlement_project_v1"])
    assert "ffcs_try_landmark_v1" not in str(PROJECT["ffcs_cancel_settlement_project_v1"])
    gate, = [mapping(v)["limit"] for k, _, v in entries(monthly) if k == "if" and "ffcs_try_discovery_v1" in str(v)]
    game = Game()
    game.scopes["scope:ffcs_settlement_project"] = game.local_state
    for old, new, ok in [(39, 39.9, False), (39, 40, True), (39, 51, True), (40, 44, False), (60, 80, False)]:
        game.local["ffcs_before_discovery_v1"] = Decimal(str(old))
        game.local_state["ffcs_settlement_progress_v1"] = Decimal(str(new))
        assert game.check(game.site, gate) == ok


def single_hazard(track, snapshot, tier, threshold):
    number = ORDINARY.get(tier)
    for mode in ("active", "disabled", "uninitialized"):
        g = Game(tier, enabled=mode != "disabled")
        if mode == "uninitialized":
            g.world.clear()
        active = mode == "active"
        for direction in TIERS:
            expected = snapshot if active and direction == track else 0
            assert g.value(g.site, f"ffcs_{direction}_tier_v1") == expected, (tier, mode)
        g.ordinary(number if active and number else 1)
        weights = {n: 1 for n in range(1, 15)}
        if active and number:
            weights.update({number: 7, number + 1: 7})
        assert g.weights == weights, (tier, mode, g.weights)
        g.choose()
        ordinary = 12 if active and number else 0
        assert g.balances() == {tier: ordinary}
        g.landmark()
        g.choose()
        assert g.balances() == {tier: ordinary + (24 if active else 0)}
        assert not any(k.startswith("b:") for k in g.local_state) and not g.owner["orders"]

    g = Game(tier)
    g.site[f"ffpa_env_{tier}_v1"] = Decimal(threshold) - Decimal("0.2")
    capped = {tier: Decimal(threshold) - Decimal("0.00001")}
    if number:
        story = deepcopy(g)
        story.ordinary(number + 1)
        story.choose(1)
        assert story.balances() == capped
        story.landmark()
        story.choose()
        assert story.balances() == capped
        assert story.site["traits"] == {"state_trait_ffpa_env_" + tier}
    g.landmark()
    cleared = deepcopy(g)
    station = f"b:building_ffpa_env_{track}_station"
    g.local_state[station] = env.station(track, staff=0)
    g.choose()
    assert g.balances() == capped
    assert g.local_state[station] == env.station(track, staff=0)
    assert g.site["traits"] == {"state_trait_ffpa_env_" + tier} and not g.owner["notices"]
    g.run(g.site, [f"ffpa_env_tick_{track}", "=", "yes"])
    # Nuclear ruins and fallout can cross the line without a station, on the next natural tick.
    natural = {"nuclear_ruins": {"nuclear_fallout": 0}, "nuclear_fallout": {}}
    assert g.balances() == natural.get(tier, capped), (tier, g.balances())
    for _ in range(3):
        if not cleared.balances():
            break
        cleared.finish_stage(track, next(iter(cleared.balances())))
    cleared.choose()
    assert not cleared.balances() and not cleared.site["traits"]


def environment():
    for track, tiers in TIERS.items():
        for snapshot, (tier, threshold) in enumerate(tiers, 1):
            single_hazard(track, snapshot, tier, threshold)

    for first, second in (("nuclear_ruins", "hydro_collapse"), ("minefield_uxo", "saline_desert"),
                          ("war_scarred", "irrigation_decay"), ("war_ruins", "hydro_collapse"),
                          ("nuclear_ruins", "saline_desert")):
        g = Game(first, second)
        g.ordinary()
        expected = {n: 1 for n in range(1, 15)}
        for tier in (first, second):
            if tier in ORDINARY:
                n = ORDINARY[tier]
                expected.update({n: 7, n + 1: 7})
        assert g.weights == expected
        g.choose()
        g.landmark()
        g = deepcopy(g)
        g.choose()
        assert g.balances() == {first: 12, second: 12}

    for track, changing, successor, other in (
            ("hazmat", "nuclear_ruins", "nuclear_fallout", "hydro_collapse"),
            ("hazmat", "war_ruins", "war_scarred", "hydro_collapse"),
            ("hydro", "saline_desert", "farmland_degradation", "minefield_uxo")):
        g = Game(changing, other)
        g.landmark()
        g.finish_stage(track, changing)
        g.choose()
        assert g.balances() == {successor: 0, other: 12} and g.owner["points"] > 0

    g = Game("war_ruins", "hydro_collapse", key="STATE_PANAMA")
    g.landmark()
    g.local_state["owner"] = sponsor()
    recovered = deepcopy(g)
    recovered.hold(recovered.owner)
    recovered.choose()
    g.choose()
    assert recovered.balances() == {"war_ruins": 12, "hydro_collapse": 12}
    assert g.balances() == {"war_ruins": 0, "hydro_collapse": 0}


def opening_landmarks(claimed):
    atlas = mapping(env.EFFECTS["ffpa_env_seed_atlas"])
    clean = {"STATE_NORTHERN_NORWAY", "STATE_WEST_SWITZERLAND"}
    samples = {
        "115": ("STATE_SINAI", "nuclear_ruins", "saline_desert"),
        "116": ("STATE_PANAMA", "war_ruins", "hydro_collapse"),
        "120": ("STATE_LIMA", "nuclear_ruins", "saline_desert"),
    }
    assert clean <= set(claimed.values())
    for event, region in claimed.items():
        g = Game(key=region)
        g.run(g.site, atlas.get("s:" + region, []))
        before = g.balances()
        assert len(before) == (0 if region in clean else 2) and not any(before.values())
        number = event.split(".")[1]
        if number in samples:
            state, first, second = samples[number]
            assert region == state and set(before) == {first, second}
        g.landmark()
        assert g.offers[0][1] == event
        g = deepcopy(g)
        g.choose()
        assert g.balances() == {tier: 12 for tier in before}, (event, region, g.balances())


def competition_and_pacing():
    regions = json.loads((ROOT / "tools/generated_phase_manifest.json").read_text())["states"]
    claimed = {}
    for region in regions:
        g = Game(key=region)
        rival = sponsor()
        other = g.hold(rival)
        g.owner[COOLDOWN] = 18
        g.landmark()
        if not g.offers:
            assert CLAIM not in g.site
            continue
        g.landmark(rival)
        g.landmark()
        assert CLAIM in g.site and len(g.offers) == 1
        assert g.offers[0][0] is g.owner
        event = g.offers[0][1]
        assert event not in claimed
        claimed[event] = region
        g.choose()
        permanent = [m for m in g.local_state["modifiers"] if m[2] == 0]
        assert permanent == [("ffcs_legacy_" + event.split(".")[1], 0, 0)]
        assert not other["modifiers"] and not g.owner["modifiers"]
        assert g.owner[COOLDOWN] == 18 and PENDING not in g.owner
        g = deepcopy(g)
        g.landmark()
        assert not g.offers
    assert set(claimed) == {f"ffcs_discovery.{i}" for i in range(101, 121)}
    assert claimed["ffcs_discovery.104"] == "STATE_HOME_COUNTIES"
    assert claimed["ffcs_discovery.116"] == "STATE_PANAMA"
    opening_landmarks(claimed)
    g = Game()
    g.roll = 20
    g.ordinary()
    assert not g.offers and PENDING not in g.owner
    g.roll = 19
    g.ordinary(3)
    g.landmark()
    assert len(g.offers) == 2 and g.owner[PENDING] and CLAIM in g.site
    g.month = 2
    g = deepcopy(g)
    g.ordinary()
    assert len(g.offers) == 2
    g.choose(1)
    g.choose()
    assert g.owner[COOLDOWN] == 20 and PENDING not in g.owner

    # Worst case: successful rolls on ten fresh crossings per month, with delayed choices.
    for concurrent in (8, 10):
        g = Game()
        seen = set()
        for month in range(340):
            g.month = month
            if g.owner.get(COOLDOWN) == month:
                del g.owner[COOLDOWN]
            if month % 23 == 1:
                g = deepcopy(g)
            for _ in range(concurrent):
                g.ordinary()
            assert len(g.offers) <= 1
            if g.offers and month % 3 == 2:
                assert COOLDOWN not in g.owner and g.owner[PENDING]
                event = g.offers[0][1]
                assert event not in seen
                seen.add(event)
                g.choose(1)
                assert g.owner[COOLDOWN] == month + 18
            live = [(k, d) for k, t, d in g.owner["modifiers"] + g.local_state["modifiers"] if month < t + d]
            assert len(live) <= 1 and all(0 < d <= 12 for k, d in live)
        assert len(seen) == 14 and PENDING not in g.owner and COOLDOWN not in g.owner
        g.site["ffpa_env_nuclear_ruins_v1"] = 0
        g.ordinary(21)
        assert g.offers[0][1] == "ffcs_discovery.21"


def rewards():
    total = 0
    for event, data in EVENTS.items():
        if event == "namespace":
            continue
        n = int(event.split(".")[1])
        choices = options(event)
        assert len(choices) in (2, 3)
        assert mapping(choices[0])["default_option"] == "yes"
        assert all("trigger" not in mapping(option) for option in choices[:2])
        for i, option in enumerate(choices):
            tier = next((t for t, k in ORDINARY.items() if k <= n <= k + 1), "nuclear_ruins")
            g = Game(tier)
            if n < 100:
                g.ordinary(n)
            else:
                g.run(g.site, ["ffcs_offer_landmark_v1", "=", ["ID", "=", str(n)]])
            assert g.offers[0][1] == event
            gate = mapping(option).get("trigger", [])
            g.scopes = g.offers[0][2]
            assert g.check(g.owner, gate)
            if gate:
                g.owner["is_ai"] = True
                g.owner["in_default"] = True
                assert not g.check(g.owner, gate)
                g.owner["in_default"] = False
                gate_name = gate[0]
                for field in {"ffcs_can_fund_lift_v1": ("net_total_income", "gold_reserves"),
                              "ffcs_can_assign_staff_v1": ("bureaucracy",),
                              "ffcs_can_requisition_v1": ("authority",)}[gate_name]:
                    old = g.owner[field]
                    g.owner[field] = -1
                    assert not g.check(g.owner, gate)
                    g.owner[field] = old
            g.choose(i)
            total += 1
            mods = g.local_state["modifiers"] + g.owner["modifiers"]
            assert sum(d > 0 for _, _, d in mods) <= 1 and all(0 <= d <= 12 for _, _, d in mods)
            assert sum(d == 0 for _, _, d in mods) == int(n >= 100)
            assert g.owner["money"] + g.owner["capital"] > 0 or g.owner["points"] or g.local_state["people"] or any(d for _, _, d in mods)
            assert (COOLDOWN in g.owner) == (n < 100)
            assert g.site["ffpa_env_" + tier + "_v1"] == (24 if n >= 100 else 12 if n >= 21 else 0)
    for size, cash, people, innovation, points in (
            (100000, 8000, 1000, 50, 1100), (5000000, 15000, 6000, 100, 2200),
            (1000000000, 1250000, 12000, 200, 4400)):
        g = Game()
        g.owner.update(total_population=size, gdp=size, country_innovation=innovation)
        assert g.value(g.owner, "ffcs_salvage_v1") == cash
        g.ordinary(8)
        research = deepcopy(g)
        g.choose()
        assert g.local_state["people"] == people
        research.choose(1)
        assert research.owner["points"] == points
    g = Game()
    del g.owner["technology_being_researched"]
    g.ordinary(11)
    g.choose()
    assert g.owner["capital"] > 0 and g.owner["money"] > 0
    for number, field, value in ((8, "culture", "cu:extra"), (11, "technology_being_researched", "extra")):
        g = Game()
        g.owner[field] = value
        g.ordinary(number)
        g.choose()
        assert g.owner["money"] > 0
    g = Game()
    g.owner["has_researchable_technology"] = False
    g.ordinary(11)
    g.choose(1)
    assert not g.owner["modifiers"] and g.owner["capital"] > 0
    g = Game()
    g.ordinary(3)
    g.choose(1)
    assert g.local_state["modifiers"] and g.owner["money"] > 0
    g = Game("nuclear_ruins")
    g.landmark()
    g.local_state["owner"] = sponsor()
    recovered = deepcopy(g)
    new = recovered.hold(recovered.owner)
    recovered.choose(1)
    assert new["people"] > 0 and new["modifiers"] and not recovered.local_state["modifiers"]
    g.choose(1)
    assert not g.local_state["modifiers"] and not g.local_state["people"] and g.owner["money"] > 0
    assert g.site["ffpa_env_nuclear_ruins_v1"] == 0
    return total


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so assertions are enabled.")
    hooks()
    environment()
    competition_and_pacing()
    total = rewards()
    assert len(EVENTS) - 1 == 42 and total == 104 and len(WORK) == 12 and len(ORDINARY) == 8
    print(f"Discovery replay passed: 42 events, {total} options, 12 tiers, 20 landmarks, 2 x 340 months")
