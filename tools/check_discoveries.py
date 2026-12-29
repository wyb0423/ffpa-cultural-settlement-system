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
args = parser.parse_args() if __name__ == "__main__" else parser.parse_args([])
sys.path.insert(0, str(args.core_balance_root.resolve() / "scripts"))

import environment_replay as env
from pdx_script import entries, mapping, parse

for folder, definitions in (("scripted_effects", env.EFFECTS), ("scripted_triggers", env.TRIGGERS),
                            ("script_values", env.VALUES)):
    for path in (ROOT / "common" / folder).glob("ffcs_discovery*.txt"):
        definitions.update(mapping(parse(path)))
EVENTS = mapping(parse(ROOT / "events/ffcs_discoveries.txt"))
BRIEFINGS = mapping(parse(ROOT / "events/ffcs_landmark_reports.txt"))
env.TRIGGERS.update(mapping(parse(ROOT / "common/scripted_triggers/ffcs_settlement_triggers.txt")))
PROJECT = mapping(parse(ROOT / "common/scripted_effects/ffcs_settlement_effects.txt"))
ART = {key for p in (ROOT / "common/static_modifiers").glob("ffcs*.txt") for key in mapping(parse(p))}
# First ID of each pair of ordinary discoveries. Independent listing, including each single-tier family.
ORDINARY = {
    "war_ruins": 29, "war_scarred": 31, "minefield_uxo": 33, "saline_desert": 35,
    "nuclear_ruins": 21, "nuclear_fallout": 21, "nuclear_meltdown": 23,
    "petrochem_toxic_severe": 25, "petrochem_toxic": 25,
    "hydro_collapse": 27, "irrigation_decay": 27, "farmland_degradation": 27,
}
WORK = {tier: threshold for tiers in TIERS.values() for tier, threshold in tiers}
CLAIM = "ffcs_landmark_claimed_v1"
PENDING = "ffcs_discovery_pending_v1"
COOLDOWN = "ffcs_discovery_cooldown_v1"
MINIMUM = "ffcs_report_minimum_v3"
FLEXIBLE = "ffcs_report_flexible_v3"


def sponsor(**extra):
    return env.country(is_country_alive=True, gold_reserves=100000, gdp=10000000, country_innovation=100, total_population=3000000,
                       bureaucracy=200, authority=200, has_researchable_technology=True, technology_being_researched="colonization",
                       modifiers=[], money=0, capital=0, points=0, scaled_debt=0,
                       research_progress={}, research_cost=20000, **extra)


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
        self.roll = self.digit = 0
        self.rolls = []
        self.project_rolls = {}
        self.block = False
        self.blocked = []
        self.block_briefings = False
        self.briefing_attempts = []
        self.local.update(ffcs_project=1, ffcs_source=1)
        for tier in tiers:
            self.run(self.site, ["ffpa_env_begin_stage", "=", ["TIER", "=", tier]])

    def hold(self, owner):
        state = env.holding(self.site, owner)
        state.update(modifiers=[], people=0)
        return state

    def value(self, s, expr):
        if isinstance(expr, str):
            if expr == "year":
                return Decimal(2050 + self.month // 12)
            if expr == "month":
                return Decimal(self.month % 12)
            if expr == "this":
                return s
            if expr.startswith("scope:"):
                name, _, rest = expr.partition(".")
                target = self.scopes[name]
                return self.value(target, rest) if rest else target
            if expr == "owner.total_population":
                return s["owner"]["total_population"]
            if expr == "investment_pool":
                return s["capital"]
            if expr == "var:ffcs_settlement_anchor_v4.state.owner":
                return s["ffcs_settlement_anchor_v4"]["state"]["owner"]
        try:
            return super().value(s, expr)
        except ArithmeticError as exc:
            raise AssertionError(expr) from exc

    def test(self, s, key, op, rhs):
        if key == "always":
            return rhs == "yes"
        if key == "exists" and rhs.startswith("var:"):
            return s.get(rhs[4:]) is not None
        if key == "exists" and rhs.startswith("scope:"):
            return rhs in self.scopes
        if key == "this" and rhs.startswith("s:"):
            return s["key"] == rhs
        if key.startswith(("scope:", "var:")) and isinstance(rhs, list):
            return self.check(self.value(s, key), rhs)
        if key == "is_homeland_of_country_cultures":
            return s["homeland"] is self.value(s, rhs)
        if key == "is_diplomatic_play_enemy_of":
            return s.get("enemy") is self.value(s, rhs)
        if isinstance(rhs, str) and (rhs.startswith("scope:") or (key.startswith("var:") and rhs == "owner")):
            left, right = self.value(s, key), self.value(s, rhs)
            if isinstance(right, dict):
                return left is right
        if key == "any_primary_culture":
            return True
        if key == "is_researching_technology":
            return s.get("technology_being_researched") == rhs
        if key == "has_technology_progress":
            (tech, _, name), (progress, operator, threshold) = entries(rhs)
            assert (tech, progress) == ("technology", "progress")
            fraction = Decimal(s["research_progress"].get(name, 0)) / s["research_cost"]
            return env.OPS[operator](fraction, Decimal(threshold))
        if key == "has_technology_researched":
            return rhs in s.get("technologies", set())
        if key == "has_law_or_variant":
            return rhs == s["law"]
        if key == "has_local_variable":
            return rhs in self.local
        if key == "scope:ffcs_crew_culture":
            return self.scopes[key] == rhs
        if key == "has_variable_list":
            return bool(s.get(rhs))
        if key == "is_target_in_variable_list":
            data = mapping(rhs)
            return any(x is self.value(s, data["target"]) for x in s.get(data["name"], []))
        return super().test(s, key, op, rhs)

    def run(self, s, body):
        for key, v in self.branch(s, body):
            if key.startswith(("scope:", "var:")):
                self.run(self.value(s, key), v)
            elif key in ("save_scope_as", "save_temporary_scope_as"):
                self.scopes["scope:" + v] = s
            elif key == "clear_saved_scope":
                self.scopes.pop("scope:" + v, None)
            elif key == "remove_variable":
                s.pop(v, None)
            elif key == "remove_local_variable":
                self.local.pop(v, None)
            elif key == "save_scope_value_as":
                row = mapping(v)
                self.scopes["scope:" + row["name"]] = self.value(s, row["value"])
            elif key == "every_in_list":
                for item in list(s[mapping(v)["variable"]]):
                    if self.check(item, mapping(v).get("limit", [])):
                        self.run(item, v)
            elif key == "add_to_variable_list":
                row = mapping(v)
                s.setdefault(row["name"], []).append(self.value(s, row["target"]))
            elif key == "while":
                n = 0
                while self.check(s, mapping(v)["limit"]):
                    n += 1
                    assert n <= 20
                    self.run(s, v)
            elif key == "trigger_event":
                event = mapping(v)["id"]
                briefing = event in BRIEFINGS
                data = mapping((BRIEFINGS if briefing else EVENTS)[event])
                saved = self.scopes, self.local
                self.scopes = {k: v for k, v in self.scopes.items() if k in (
                    "scope:ffcs_recipient", "scope:ffcs_discovery_region", "scope:ffcs_ticket")}
                self.local = {}
                try:
                    if briefing:
                        self.briefing_attempts.append(event)
                    assert self.check(s, data["trigger"]), event
                    blocked = self.block_briefings if briefing else self.block
                    if blocked:
                        self.blocked.append((s, event, self.scopes))
                    else:
                        self.run(s, data.get("immediate", []))
                        if briefing:
                            s["notices"].append(event)
                        else:
                            self.offers.append((s, event, self.scopes))
                finally:
                    self.scopes, self.local = saved
            elif key == "post_notification" and v == "ffcs_landmark_result":
                s["notices"].append(v)
            elif key == "random":
                assert mapping(v)["chance"] == "40"
                roll = self.project_rolls.get(self.local["ffcs_project"], self.roll)
                if (self.rolls.pop(0) if self.rolls else roll) < 40:
                    self.run(s, v)
            elif key == "random_list" and "ffcs_offer_discovery_v1" not in str(v):
                digits = [row for _, _, row in entries(v)]
                assert len(digits) == 10
                self.run(s, digits[self.digit])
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
                s["has_modifier"].add(row["name"])
                s["modifiers"].append((row["name"], self.month, int(row.get("months", 0))))
            elif key == "remove_modifier":
                s["has_modifier"].remove(v)
                s["modifiers"] = [m for m in s["modifiers"] if m[0] != v]
            elif key == "create_pop":
                row = mapping(v)
                assert row["culture"] == "han" and row["pop_type"] in ("machinists", "engineers", "laborers")
                size = self.value(s, row["size"])
                s["people"] += size
                s["state_population"] += size
            elif key == "add_technology_progress":
                row = mapping(v)
                tech = row["technology"]
                assert s["technology_being_researched"] == tech
                # Keep the pacing counter separate from the current technology.
                s["points"] += int(row["progress"])
                progress = s["research_progress"]
                progress[tech] = progress.get(tech, 0) + int(row["progress"])
                if progress[tech] >= s["research_cost"]:
                    s.setdefault("technologies", set()).add(tech)
                    progress.pop(tech)
                    s.pop("technology_being_researched")
            elif key in ("add_treasury", "add_investment_pool"):
                amount = self.value(s, v)
                s["money" if key == "add_treasury" else "capital"] += amount
                if key == "add_treasury":
                    s["gold_reserves"] += amount
            elif key == "hidden_effect":
                self.run(s, v)
            elif key not in ("trigger", "chance", "name", "variable", "order_by", "position", "check_range_bounds", "default_option", "ai_chance", "custom_tooltip"):
                super().run(s, [key, "=", v])

    def ordinary(self, number=None):
        self.draw = number
        self.register(self.local_state)
        self.tick()

    def register(self, state):
        state["ffcs_settlement_sponsor_v1"] = self.owner
        active = self.owner.setdefault("ffcs_active_settlement_states_v1", [])
        if not any(x is state for x in active):
            active.append(state)
        self.scopes["scope:ffcs_settlement_sponsor"] = self.owner
        self.run(state, ["ffcs_number_project_v2", "=", "yes", "ffcs_try_discovery_v1", "=", "yes"])

    def complete(self, state):
        self.scopes["scope:ffcs_settlement_state_region"] = state["state_region"]
        self.run(state, ["ffcs_archive_report_v2", "=", "yes"])
        self.owner["ffcs_active_settlement_states_v1"] = [
            x for x in self.owner["ffcs_active_settlement_states_v1"] if x is not state]
        state.pop("ffcs_report_rank_v2", None)

    def tick(self):
        for timer in (COOLDOWN, MINIMUM, FLEXIBLE):
            if self.owner.get(timer, self.month + 1) <= self.month:
                del self.owner[timer]
        self.run(self.owner, ["ffcs_tick_reports_v2", "=", "yes"])

    def audit(self):
        if self.site.get("ffcs_lm_grace_v2", self.month + 1) <= self.month:
            del self.site["ffcs_lm_grace_v2"]
        for name, _, steps in entries(env.EFFECTS["ffcs_audit_landmarks_v2"]):
            if name == self.site["key"]:
                self.run(self.site, steps)
                return
        raise AssertionError(self.site["key"])

    def landmark(self, actor=None):
        self.local.update(ffcs_project=1, ffcs_source=1)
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
        self.local = {}
        self.run(self.owner, options(event)[choice])
        self.run(self.owner, mapping(EVENTS[event]).get("after", []))
        self.scopes = {"scope:ffcs_settlement_sponsor": self.owner}

    def runner(self, original_owner, order):
        rival = sponsor(law="law_type:law_colonial_resettlement", technologies={"colonization"})
        state = self.hold(rival)
        state.update(homeland=rival, ffcs_settlement_sponsor_v1=rival, ffcs_settlement_progress_v1=55,
                     ffcs_settlement_phase_v1=2, ffcs_arrival_v2=order, ffcs_project_number_v2=order + 10,
                     ffcs_settlement_route_v2=1, ffcs_settlement_original_owner_v1=original_owner,
                     ffcs_settlement_provinces_v2=[1], ffcs_settlement_anchor_v4={"state": state})
        return state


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
            weights = {number: 7, number + 1: 7}
            repeat = Game(tier)
            repeat.owner["ffcs_seen_hazard_v2"] = True
            repeat.ordinary(number)
            assert repeat.weights == {**{n: 1 for n in range(1, 15)}, **weights}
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
    assert g.site["traits"] == {"state_trait_ffpa_env_" + tier} and g.owner["notices"] == ["ffcs_landmark_result"]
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
        g.owner["ffcs_seen_hazard_v2"] = True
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
        "117": ("STATE_MALAYA", "nuclear_ruins", "irrigation_decay"),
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
    g.roll = 40
    g.ordinary()
    assert not g.offers and PENDING not in g.owner
    g.roll = 39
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


def check_expired_choice(game, event, option, gate):
    """Lose eligibility after opening. Compare the third choice with the default outcome."""
    tips = [v for key, _, v in entries(option) if key == "custom_tooltip"]
    assert tips == [gate + "_tt", "ffcs_discovery_control_tt", "ffcs_discovery_fallback_tt"], event
    fallback = deepcopy(game)
    fallback.owner["in_default"] = True
    first = deepcopy(fallback)
    fallback.choose(2)
    first.choose(0)
    for key in ("money", "capital", "points", "modifiers", "ffcs_count_answered_v2", COOLDOWN):
        assert fallback.owner[key] == first.owner[key], (event, key)
    for key in ("people", "modifiers"):
        assert fallback.local_state[key] == first.local_state[key], (event, key)
    assert fallback.balances() == first.balances() and PENDING not in fallback.owner


def rewards():
    total = 0
    gated = 0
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
                if n < 21:
                    g.owner["ffcs_seen_hazard_v2"] = True
                g.ordinary(n)
            else:
                g.run(g.site, ["ffcs_offer_landmark_v1", "=", ["ID", "=", str(n)]])
            assert g.offers[0][1] == event
            gate = mapping(option).get("trigger", [])
            g.scopes = g.offers[0][2]
            assert g.check(g.owner, gate)
            if gate:
                assert i == 2
                check_expired_choice(g, event, option, gate[0])
                gated += 1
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
            if n >= 100:
                assert g.site["ffcs_lm_phase_v2"] == 4, (event, i, "unverified payment")
            else:
                assert f"ffcs_interrupted_{n}_v2" not in g.owner
                assert f"ffcs_seen_discovery_{n}_v1" in g.owner
            assert g.site["ffpa_env_" + tier + "_v1"] == (24 if n >= 100 else 12 if n >= 21 else 0)
    assert gated == 28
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


def queue_scenarios():
    # No active projects remain. Pruning, ordinary misses and the guarantee all run in one pulse.
    g = Game("war_ruins", "hydro_collapse", key="STATE_PANAMA")
    g.owner[COOLDOWN] = 18
    for i in range(5):
        state = g.local_state if i == 0 else env.holding(env.region(), g.owner, modifiers=[], people=0)
        g.digit = 9 - i
        g.register(state)
        g.complete(state)
        g.tick()
    assert g.owner["ffcs_count_registered_v2"] == 5 and "ffcs_count_attempts_v2" not in g.owner
    assert not g.owner["ffcs_active_settlement_states_v1"]
    g.month = 18
    fast = deepcopy(g)
    fast.draw = 29
    fast.tick()
    assert set(fast.weights) == {29, 30, 27, 28} and fast.owner["ffcs_report_project_v2"] == 1
    assert "ffcs_seen_hazard_v2" not in fast.owner
    fast.choose()
    assert fast.owner["ffcs_seen_hazard_v2"]
    fast.landmark()
    duplicate = fast.offers[0]
    fast.choose()
    fast.offers.append(duplicate)
    fast.choose()
    assert fast.balances() == {"war_ruins": 24, "hydro_collapse": 12}
    assert fast.owner["notices"] == ["ffcs_landmark_result"]
    g.rolls = [40, 99]
    g.tick()
    assert len(g.offers) == 1 and g.owner["ffcs_count_guaranteed_v2"] == 1
    assert g.owner["ffcs_count_misses_v2"] == g.owner["ffcs_count_failed_rolls_v2"] == 2
    assert g.owner["ffcs_report_project_v2"] == 4
    g.choose()
    assert g.owner["ffcs_count_misses_v2"] == 0 and "ffcs_seen_hazard_v2" not in g.owner
    g.month = 23
    g.tick()
    assert "ffcs_count_expired_v2" not in g.owner
    # A save from the fixed 18/24 policy retains its two stored deadlines.
    previous = deepcopy(g)
    for slot in range(10):
        key = f"ffcs_slot_{slot}_until_v2"
        if key in previous.owner:
            previous.owner[key] -= 24
    previous.month = 24
    previous.tick()
    assert previous.owner["ffcs_count_expired_v2"] == 2 and previous.owner[COOLDOWN] == 36
    g = deepcopy(g)
    g.month = 24
    g.tick()
    assert "ffcs_count_expired_v2" not in g.owner and g.owner[COOLDOWN] == 36
    g.month = 30
    g.tick()
    assert len(g.offers) == 1 and g.owner["ffcs_count_attempts_v2"] == 4
    g = Game()
    for i in range(11):
        state = env.holding(env.region(), g.owner)
        g.register(state)
        g.complete(state)
    g.register(state)
    g.complete(state)
    assert g.owner["ffcs_count_overflow_v2"] == 2
    g = Game("war_ruins")
    g.register(g.local_state)
    g.complete(g.local_state)
    g.month = 8
    g.register(g.local_state)
    g.complete(g.local_state)
    assert g.owner["ffcs_count_merged_v2"] == 1
    g.finish_stage("hazmat", "war_ruins")
    g.tick()
    assert set(g.weights) == {31, 32} and g.owner["ffcs_report_project_v2"] == 1
    g = Game("minefield_uxo", "saline_desert")
    g.roll = 99
    g.ordinary()
    g.ordinary()
    g = deepcopy(g)
    g.register(g.local_state)
    g.complete(g.local_state)
    g.local_state["owner"] = sponsor()
    g.tick()
    assert g.owner["ffcs_count_lost_v2"] == 1 and g.owner["ffcs_count_misses_v2"] == 2
    g.local_state["owner"] = g.owner
    g.ordinary(36)
    assert set(g.weights) == {33, 34, 35, 36}
    g.choose()
    assert g.balances() == {"minefield_uxo": 0, "saline_desert": 12}
    g = Game("war_ruins", "saline_desert")
    g.ordinary(29)
    assert set(g.weights) == {29, 30, 35, 36}
    g.owner["net_total_income"] = -10
    g.choose(2)
    assert not g.owner["capital"] and g.owner["money"] == 7500
    g = Game()
    g.roll = 99
    g.ordinary()
    g.ordinary()
    g.block = True
    g.ordinary(3)
    assert PENDING in g.owner and len(g.blocked) == 1
    g.month = 1
    g.tick()
    assert len(g.blocked) == 2
    g.month = 2
    g.tick()
    assert PENDING not in g.owner and COOLDOWN not in g.owner and g.owner["ffcs_count_misses_v2"] == 2
    assert "ffcs_seen_discovery_3_v1" not in g.owner and g.owner["ffcs_count_undelivered_v2"] == 1
    g.block = False
    g.ordinary(3)
    g.offers.insert(0, g.blocked[0])
    g.choose()
    assert PENDING in g.owner and not g.owner["money"]
    g.month = 8
    g.tick()
    assert g.owner[COOLDOWN] == 26 and g.owner["ffcs_count_timed_out_v2"] == 1
    g.choose()
    assert g.owner["ffcs_count_answered_v2"] == 1
    g = Game()
    g.register(g.local_state)
    g.local_state["ffcs_arrival_v2"] = 17
    g.scopes["scope:ffcs_old_settlement_project"] = g.local_state
    target = g.hold(g.owner)
    g.run(target, ["ffcs_copy_discovery_identity_v2", "=", "yes"])
    for k in ("project_number", "arrival", "report_rank"):
        assert target[f"ffcs_{k}_v2"] == g.local_state[f"ffcs_{k}_v2"]


def landmark_faults():
    for block_again in (False, True):
        g = Game("war_ruins", "hydro_collapse", key="STATE_PANAMA")
        g.block = True
        g.landmark()
        g.audit()
        assert g.site["ffcs_lm_ticket_v2"] == 1 and not g.offers
        g = deepcopy(g)
        g.month = 1
        g.block = block_again
        g.audit()
        assert g.site["ffcs_lm_ticket_v2"] == 2
        g.offers.insert(0, g.blocked[0])
        g.choose()
        assert g.owner["money"] == 0
        g.finish_stage("hazmat", "war_ruins")
        g.month = 2 if block_again else 7
        g.audit()
        assert g.site["ffcs_lm_phase_v2"] == 4 and g.site["ffcs_lm_pick_v2"] == 1
        assert g.site["ffcs_lm_default_v2"] == (1 if block_again else 2)
        assert g.balances() == {"war_scarred": 0, "hydro_collapse": 12}
        assert g.owner["money"] == 37500
        g.audit()
        if g.offers:
            g.choose(1)
        assert g.owner["money"] == 37500 and not g.local_state["people"]
    g = Game(key="STATE_TEXAS")
    g.landmark()
    g.choose(1)
    assert g.owner["capital"] == 75000
    rival = sponsor()
    g.local_state["owner"] = rival
    g.audit()
    assert g.site["ffcs_lm_mark_v2"] == 2 and not g.local_state["modifiers"]
    assert rival["notices"] == ["ffcs_landmark_report.103"] and rival["capital"] == 0
    new = g.hold(g.owner)
    g.audit()
    g.audit()
    assert g.site["ffcs_lm_mark_v2"] == 1 and len(new["modifiers"]) == 1
    assert g.site["ffcs_count_mark_repairs_v2"] == 1 and len(rival["notices"]) == 1
    assert g.owner["capital"] == 75000 and len(g.owner["ffcs_landmarks_v2"]) == 1
    g = Game(key="STATE_BEIJING")
    g.landmark()
    g.local_state["owner"] = sponsor()
    g.choose(1)
    assert g.owner["money"] == 60000 and g.site["ffcs_lm_local_v2"] == 3
    g.local_state["owner"] = g.owner
    g.audit()
    assert g.site["ffcs_lm_mark_v2"] == 3 and not g.local_state["modifiers"]
    g = Game("war_ruins", key="STATE_PANAMA")
    g.landmark()
    g.site.update(ffcs_lm_phase_v2=3, ffcs_lm_pick_v2=1, ffcs_lm_national_v2=1, ffcs_lm_entitled_v2=True)
    g.audit()
    assert g.site["ffcs_lm_phase_v2"] == 5 and g.owner["money"] == 7500
    assert g.site["ffcs_lm_national_v2"] == 1 and g.balances() == {"war_ruins": 24}
    g.choose(1)
    g.audit()
    assert g.owner["money"] == 7500 and g.balances() == {"war_ruins": 24}
    g = Game(key="STATE_HOME_COUNTIES")
    g.landmark()
    original = g.owner
    original["is_country_alive"] = False
    target = g.local_state["owner"] = sponsor(is_country_type="decentralized")
    rivals = [g.runner(target, order)["owner"] for order in (6, 5)]
    g.audit()
    assert g.site["ffcs_lm_winner_v2"] is original
    g.month = 1
    g.audit()
    assert g.site["ffcs_lm_winner_v2"] is rivals[1] and g.site["ffcs_lm_source_v2"] == 3
    g.choose()
    g.choose()
    assert original["money"] == 0 and rivals[1]["money"] == 60000
    g = Game(key="STATE_TEXAS")
    g.site[CLAIM] = True
    g.landmark()
    g.audit()
    assert not g.offers and "ffcs_lm_phase_v2" not in g.site


def simultaneous_reports():
    # Two landmarks, ten operating carriers, mixed eligible and exhausted queues.
    g = Game("war_ruins", key="STATE_TEXAS")
    states = [g.local_state] + [env.holding(env.region(), g.owner, modifiers=[], people=0) for _ in range(9)]
    for i, state in enumerate(states):
        g.digit = 9 - i
        g.register(state)
    g.landmark()
    texas = g.site
    g.site = env.region()
    g.site["key"] = "s:STATE_PANAMA"
    g.hold(g.owner)
    g.landmark()
    g.tick()
    assert len(g.offers) == 3 and g.owner["ffcs_report_project_v2"] == 1
    assert sum("ffcs_report_rank_v2" in state for state in states) == 9
    g.choose(1)
    g.choose()
    g.choose()
    assert texas["ffcs_lm_pick_v2"] == 2 and g.site["ffcs_lm_pick_v2"] == 1
    assert g.owner[COOLDOWN] == 18 and len(g.owner["ffcs_landmarks_v2"]) == 2
    g.owner["ffcs_count_misses_v2"] = 2
    for n in range(1, 15):
        g.owner[f"ffcs_seen_discovery_{n}_v1"] = True
    g.month = 18
    g.tick()
    assert not g.offers and g.owner["ffcs_count_exhausted_v2"] == 9
    assert g.owner["ffcs_count_misses_v2"] == 2 and g.owner["ffcs_count_attempts_v2"] == 1

    # A dispatch to an obsolete tier cannot give work to the successor.
    g = Game("war_ruins")
    g.block = True
    g.ordinary(29)
    g.finish_stage("hazmat", "war_ruins")
    g.block = False
    g.month = 1
    g.tick()
    assert not g.offers and PENDING not in g.owner and "ffcs_seen_hazard_v2" not in g.owner
    assert not g.balances()["war_scarred"]

    # The first match guarantee survives a clean find and a cooldown. No land, no paid cost.
    g = Game()
    g.ordinary(1)
    g.choose()
    g.site["ffpa_env_war_scarred_v1"] = 0
    g.month = 18
    g.ordinary(31)
    assert set(g.weights) == {31, 32}
    g.local_state["owner"] = sponsor()
    g.choose(2)
    assert g.owner["money"] == 60000 and not g.owner["modifiers"]

    # Ten real state references, refresh the cohort only as the previous one is consumed.
    g = Game()
    active = []
    replies = []
    for month in range(340):
        g.month = month
        active = [s for s in active if "ffcs_report_rank_v2" in s]
        g.owner["ffcs_active_settlement_states_v1"] = active
        while len(active) < 10:
            state = env.holding(env.region(), g.owner, modifiers=[], people=0)
            g.digit = len(active)
            g.register(state)
        g.roll = 90 if month % 4 else 12
        g.tick()
        if month % 13 == 0:
            g = deepcopy(g)
            active = g.owner["ffcs_active_settlement_states_v1"]
        assert len(g.offers) <= 1
        if g.offers:
            replies.append(month)
            g.choose()
    assert len(replies) == 14 and min(b-a for a, b in zip(replies, replies[1:])) >= 18
    assert g.owner["ffcs_count_guaranteed_v2"] > 0


def pacing_experiment():
    # Enumerate every possible roll path, without sampling the guarantee.
    from fractions import Fraction
    from random import Random
    from statistics import mean

    def paths(attempts, misses=0):
        if attempts == 0:
            yield 0, Fraction(1)
            return
        p = Fraction(1) if misses == 2 else Fraction(2, 5)
        for count, mass in paths(attempts - 1):
            yield count + 1, p * mass
        if p < 1:
            for count, mass in paths(attempts - 1, misses + 1):
                yield count, (1 - p) * mass

    for attempts, expected in ((1, 0.40), (3, 1.42), (5, 2.39), (10, 4.96)):
        results = list(paths(attempts))
        assert sum(mass for _, mass in results) == 1
        assert round(float(sum(n * mass for n, mass in results)), 2) == expected
        assert attempts < 3 or all(n > 0 for n, _ in results)

    # The two instant-draw controls discard blocked crossings. The fixed queue
    # stores the previous deadlines and has no early eligibility flag.
    expected_queue = {
        "spaced": ((5.18, 0), (5.18, 0)),
        "grouped": ((3.88, 2.80), (5.14, 0.14)),
        "five": ((1.92, 1.22), (2.48, 0.02)),
        "ten": ((2.00, 6.14), (3.96, 2.58)),
    }
    print("50 seeds: schedule policy reports longest_gap blocked expired treasury investment research people")
    for label, dates in (("spaced", list(range(0, 200, 20))),
                         ("grouped", [0] * 5 + [36] * 5), ("five", [0] * 5), ("ten", [0] * 10)):
        modes = ("fixed", "queue")
        if label in ("spaced", "grouped"):
            modes = ("legacy", "40-only", *modes)
        for mode in modes:
            queued = mode in ("fixed", "queue")
            results = []
            for seed in range(50):
                g = Game()
                rng = Random(seed)
                rolls = [rng.randrange(100) for _ in dates]
                catalog = rng.sample(range(1, 15), 14)
                received = []
                lost = 0
                for month in range(dates[-1] + 49):
                    g.month = month
                    g.draw = catalog[len(received)]
                    for j, date in enumerate(dates):
                        if date != month:
                            continue
                        state = env.holding(env.region(), g.owner, modifiers=[], people=0)
                        if queued:
                            g.digit = j
                            g.register(state)
                            g.complete(state)
                            if mode == "fixed":
                                slot, = (i for i in range(10) if g.owner.get(f"ffcs_slot_{i}_project_v2") == j + 1)
                                g.owner[f"ffcs_slot_{slot}_until_v2"] = g.value(g.owner, "ffcs_calendar_v2") + 24
                            g.project_rolls[j + 1] = rolls[j]
                        elif g.owner.get(COOLDOWN, 0) > month:
                            lost += 1
                        elif rolls[j] < (20 if mode == "legacy" else 40):
                            g.register(state)
                            g.complete(state)
                            g.tick()
                            received.append(month)
                            g.choose()
                    if queued:
                        # All fixtures retain land and have enough unplayed general stories.
                        now = g.value(g.owner, "ffcs_calendar_v2")
                        ready = sum(g.owner.get(f"ffcs_slot_{i}_until_v2", 0) > now for i in range(10))
                        g.tick()
                        assert len(g.offers) <= 1
                        if g.offers:
                            if received and month - received[-1] < 18:
                                assert mode == "queue" and ready >= 2 and month - received[-1] >= 12
                            received.append(month)
                            g.choose()
                            if mode == "fixed":
                                g.owner.pop(FLEXIBLE)
                gaps = [b - a for a, b in zip(received, received[1:])]
                if mode != "queue" or label == "spaced":
                    assert all(gap >= 18 for gap in gaps)
                if queued:
                    assert g.owner["ffcs_count_attempts_v2"] + g.owner.get("ffcs_count_expired_v2", 0) == len(dates)
                silent = max(b - a for a, b in zip([0] + received, received + [month]))
                results.append((len(received), silent, lost, g.owner.get("ffcs_count_expired_v2", 0),
                                int(g.owner["money"]), int(g.owner["capital"]), g.owner["points"],
                                int(sum(state["people"] for state in g.owner["states"]))))
            averages = [round(float(mean(col)), 2) for col in zip(*results)]
            if queued:
                assert (averages[0], averages[3]) == expected_queue[label][mode == "queue"], (label, mode, averages)
            print(label, mode, *averages)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so assertions are enabled.")
    hooks()
    environment()
    competition_and_pacing()
    queue_scenarios()
    landmark_faults()
    simultaneous_reports()
    pacing_experiment()
    total = rewards()
    assert len(EVENTS) - 1 == 50 and total == 128 and len(WORK) == 12 and len(ORDINARY) == 12
    print(f"Discovery replay passed: 50 events, {total} options, 12 tiers, 20 landmarks, 3 x 340 months")
