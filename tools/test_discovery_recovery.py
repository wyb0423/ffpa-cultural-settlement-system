"""Run production discovery scripts with one missing effect or a suspended payment."""
from copy import deepcopy
from decimal import Decimal
import unittest

from check_discoveries import CLAIM, COOLDOWN, PENDING, Game, entries, env, sponsor


class Interrupted(Exception):
    pass


class FaultGame(Game):
    skip = cut = None

    def branch(self, state, body):
        for key, value in super().branch(state, body):
            if key == self.cut:
                self.cut = None
                raise Interrupted
            if key != self.skip:
                yield key, value

    def resume(self, month=1):
        self.local.clear()
        self.scopes.clear()
        self.month = month
        self.audit()


class DiscoveryRecoveryTests(unittest.TestCase):
    def competition(self):
        g = FaultGame(key="STATE_TEXAS")
        g.landmark()
        g.owner["is_country_alive"] = False
        target = g.local_state["owner"] = sponsor(is_country_type="decentralized")
        later, first = (g.runner(target, order) for order in (3, 2))
        g.audit()
        self.assertIs(g.site["ffcs_lm_winner_v2"], g.owner)
        return g, first, later

    def test_runner_must_still_qualify_before_country_cleanup(self):
        for reason in ("none", "law", "anchor", "original", "technology", "enemy", "homeland", "route", "port"):
            with self.subTest(reason=reason):
                g, first, later = self.competition()
                country = first["owner"]
                if reason == "law":
                    country["law"] = "law_type:law_no_colonial_affairs"
                elif reason == "anchor":
                    first["ffcs_settlement_anchor_v4"]["state"] = g.local_state
                elif reason == "original":
                    first["ffcs_settlement_original_owner_v1"] = sponsor(is_country_type="decentralized")
                elif reason == "technology":
                    country["technologies"].clear()
                elif reason == "enemy":
                    country["enemy"] = g.local_state["owner"]
                elif reason == "homeland":
                    first["homeland"] = None
                elif reason == "route":
                    first.pop("ffcs_settlement_route_v2")
                elif reason == "port":
                    first["ffcs_settlement_route_v2"] = 2
                    country["has_port_country"] = False
                expected = first if reason == "none" else later
                g.resume()
                self.assertIs(g.site["ffcs_lm_winner_v2"], expected["owner"])
                self.assertEqual(g.site["ffcs_lm_project_v2"], expected["ffcs_project_number_v2"])
                g.choose(1)  # stale first window
                g.choose(1)
                self.assertEqual(expected["owner"]["capital"], 75000)
                self.assertEqual(country["capital"] + later["owner"]["capital"], 75000)

    def test_no_runner_releases_without_reusing_the_old_ticket(self):
        g, first, later = self.competition()
        first["owner"]["law"] = later["owner"]["law"] = None
        g.resume()
        self.assertNotIn(CLAIM, g.site)
        self.assertNotIn("ffcs_lm_phase_v2", g.site)
        self.assertGreater(g.site["ffcs_lm_ticket_v2"], 1)
        newcomer = sponsor()
        g.hold(newcomer)
        g.landmark(newcomer)
        self.assertIs(g.site["ffcs_lm_winner_v2"], newcomer)

    def test_dead_callback_cannot_preempt_release(self):
        g, first, _ = self.competition()
        dead = g.owner
        g.choose(1)
        self.assertEqual(dead["capital"], 0)
        self.assertNotIn("ffcs_lm_pick_v2", g.site)
        g.resume()
        self.assertIs(g.site["ffcs_lm_winner_v2"], first["owner"])

    def test_payment_requires_a_result_and_never_replays_unknown_items(self):
        for region, pick, effect, field in (
                ("TEXAS", 1, "ffcs_national_capital_v2", "lm_national"),
                ("TEXAS", 1, "add_investment_pool", "lm_national"),
                ("TEXAS", 0, "add_technology_progress", "lm_national"),
                ("PANAMA", 0, "add_treasury", "lm_national"),
                ("PANAMA", 1, "create_pop", "lm_local"),
                ("TEXAS", 1, "ffpa_env_prepare_hazmat", "work_hazmat"),
                ("PANAMA", 1, "ffpa_env_prepare_hydro", "work_hydro")):
            with self.subTest(effect=effect):
                g = FaultGame("war_ruins", "hydro_collapse", key="STATE_" + region)
                g.landmark()
                g.skip = effect
                g.choose(pick)
                self.assertEqual(g.site["ffcs_" + field + "_v2"], 1)
                self.assertEqual(g.site["ffcs_lm_phase_v2"], 5)
                def totals():
                    return (g.owner["money"], g.owner["capital"], g.owner["points"],
                            g.local_state["people"], g.balances())
                before = totals()
                g.skip = None
                g.resume(8)
                self.assertEqual(totals(), before)
                self.assertEqual(g.site["ffcs_lm_phase_v2"], 5)

    def test_caps_and_split_license(self):
        for balance in ("479.8", "479.99999"):
            g = FaultGame("war_ruins", key="STATE_TEXAS")
            g.site["ffpa_env_war_ruins_v1"] = Decimal(balance)
            g.landmark()
            g.owner.pop("technology_being_researched")
            broken = deepcopy(g)
            g.choose()
            self.assertEqual(g.site["ffcs_lm_phase_v2"], 4)
            self.assertEqual(g.site["ffcs_lm_national_v2"], 3)
            self.assertEqual(g.balances()["war_ruins"], Decimal("479.99999"))
            broken.skip = "add_investment_pool"
            broken.choose()
            self.assertEqual(broken.site["ffcs_lm_phase_v2"], 5)
            self.assertEqual(broken.owner["money"], 37500)

    def test_existing_bonus_cannot_prove_refresh_and_keeps_the_paid_national_part(self):
        g = FaultGame(key="STATE_PANAMA")
        g.local_state["has_modifier"].add("ffcs_refitting")
        g.landmark()
        g.choose()
        self.assertEqual(g.site["ffcs_lm_national_v2"], 2)
        self.assertEqual(g.site["ffcs_lm_local_v2"], 1)
        self.assertEqual(g.site["ffcs_lm_phase_v2"], 5)
        g.resume()
        self.assertEqual(g.owner["money"], 37500)

    def test_twenty_landmarks_in_reverse_across_research_completion(self):
        g = Game()
        other = sponsor()
        sites = []
        for key, _, _ in entries(env.EFFECTS["ffcs_audit_landmarks_v2"]):
            g.site = g.world[key] = env.region()
            g.site["key"] = key
            sites.append(g.site)
            g.hold(g.owner)
            g.hold(other)
            g.landmark()
        self.assertEqual(len(g.offers), 20)
        g = deepcopy(g)
        g.offers.reverse()
        while g.offers:
            g.choose(1)
        self.assertIn("colonization", g.owner["technologies"])
        self.assertNotIn("technology_being_researched", g.owner)
        self.assertEqual(g.world["s:STATE_HOME_COUNTIES"]["ffcs_lm_national_v2"], 3)
        other = g.world["s:STATE_TEXAS"]["states"][1]["owner"]
        for month in (1, 2):
            g.month = month
            g.scopes.clear()
            g.local.clear()
            g.run(g.world, ["ffcs_audit_landmarks_v2", "=", "yes"])
        for site in sites:
            current = g.world[site["key"]]
            self.assertIs(current["ffcs_lm_winner_v2"], g.owner)
            self.assertEqual(current["ffcs_lm_pick_v2"], 2)
            self.assertEqual(current["ffcs_lm_phase_v2"], 4)
            self.assertEqual(current["ffcs_lm_mark_v2"], 1)
        self.assertEqual(len(other["notices"]), 20)
        self.assertEqual(len(set(other["notices"])), 20)
        self.assertEqual(len(other["ffcs_landmarks_v2"]), 20)
        self.assertFalse(other["money"] or other["capital"] or other["points"])

    def test_incomplete_answer_snapshot_cannot_pay_on_resume(self):
        g = FaultGame("war_ruins", key="STATE_PANAMA")
        g.landmark()
        g.cut = "ffcs_lm_check_work_v2"
        with self.assertRaises(Interrupted):
            g.choose(1)
        g.resume()
        self.assertEqual(g.site["ffcs_lm_phase_v2"], 5)
        self.assertEqual(g.local_state["people"], 0)
        self.assertFalse(g.local_state["modifiers"])
        self.assertEqual(g.balances()["war_ruins"], 0)

    def test_land_lost_during_resume_does_not_transfer_rights_to_a_new_owner(self):
        g = FaultGame("war_ruins", key="STATE_PANAMA")
        g.landmark()
        g.cut = "ffcs_settle_landmark_v2"
        with self.assertRaises(Interrupted):
            g.choose(1)
        g.local_state["owner"] = sponsor()
        g.resume()
        self.assertEqual(g.owner["money"], 60000)
        self.assertEqual(g.balances()["war_ruins"], 0)
        self.assertEqual(g.site["ffcs_lm_mark_v2"], 2)
        self.assertEqual(g.local_state["people"], 0)
        self.assertFalse(g.local_state["modifiers"])
        g.local_state["owner"] = g.owner
        g.resume(2)
        self.assertEqual(g.site["ffcs_lm_mark_v2"], 1)
        self.assertEqual(g.owner["money"], 60000)
        self.assertEqual(g.local_state["people"], 0)
        self.assertEqual(g.balances()["war_ruins"], 0)

    def test_reoccupation_cannot_restore_answer_day_rights(self):
        for pick in (0, 1):
            g = FaultGame("war_ruins", "hydro_collapse", key="STATE_PANAMA")
            g.landmark()
            g.local_state["owner"] = sponsor()
            g.cut = "ffcs_settle_landmark_v2"
            with self.assertRaises(Interrupted):
                g.choose(pick)
            g = deepcopy(g)
            g.local_state["owner"] = g.owner
            g.resume()
            self.assertEqual(g.owner["money"], 60000)
            self.assertEqual(g.local_state["people"], 0)
            self.assertFalse(g.local_state["modifiers"])
            self.assertEqual(g.site["ffcs_lm_mark_v2"], 3)
            self.assertEqual(g.site["ffcs_lm_local_v2"], 3)
            self.assertEqual(g.balances(), {"war_ruins": 0, "hydro_collapse": 0})

    def test_tier_mismatch_at_answer_or_delivery_forfeits_only_that_track(self):
        for mismatch_at_choice in (True, False):
            g = FaultGame("war_ruins", "hydro_collapse", key="STATE_PANAMA")
            g.landmark()
            if mismatch_at_choice:
                g.site.pop("ffpa_env_war_ruins_v1")
            g.cut = "ffcs_settle_landmark_v2"
            with self.assertRaises(Interrupted):
                g.choose(1)
            if mismatch_at_choice:
                g.site["ffpa_env_war_ruins_v1"] = 0
            else:
                g.finish_stage("hazmat", "war_ruins")
            g.resume()
            self.assertEqual(g.site["ffcs_work_hazmat_v2"], 6)
            self.assertEqual(g.balances()["hydro_collapse"], 12)
            self.assertEqual(g.local_state["people"], 7200)

    def test_briefing_receipt_retry_and_no_reward(self):
        for block_retry in (True, False):
            g = FaultGame(key="STATE_TEXAS")
            g.landmark()
            g.choose(1)
            other = g.local_state["owner"] = sponsor()
            g.block_briefings = True
            g.audit()
            g.audit()
            self.assertNotIn("ffcs_read_103_v2", other)
            self.assertEqual(len(g.briefing_attempts), 1)
            g.block_briefings = block_retry
            g.resume()
            g.resume(2)
            self.assertEqual(len(g.briefing_attempts), 2)
            self.assertEqual("ffcs_read_103_v2" in other, not block_retry)
            self.assertEqual(other["notices"], [] if block_retry else ["ffcs_landmark_report.103"])
            self.assertEqual(len(other["ffcs_landmarks_v2"]), 1)
            self.assertEqual(other["capital"], 0)
            self.assertEqual(g.owner["capital"], 75000)

    def test_interrupted_story_is_excluded_even_after_cooldown(self):
        for number, track in ((1, "general"), (29, "hazmat"), (35, "hydro")):
            with self.subTest(number=number):
                g = FaultGame(*{1: (), 29: ("war_ruins",), 35: ("saline_desert",)}[number])
                g.ordinary(number)
                g.cut = "ffcs_bonus_" + track + "_v2"
                with self.assertRaises(Interrupted):
                    g.choose()
                self.assertIn(f"ffcs_interrupted_{number}_v2", g.owner)
                before = g.owner["money"]
                g = deepcopy(g)
                g.month = 6
                g.tick()
                self.assertNotIn(PENDING, g.owner)
                self.assertEqual(g.owner[COOLDOWN], 24)
                self.assertEqual(g.owner["ffcs_count_interrupted_v2"], 1)
                self.assertNotIn("ffcs_count_answered_v2", g.owner)
                self.assertNotIn(f"ffcs_seen_discovery_{number}_v1", g.owner)
                self.assertNotIn("ffcs_seen_hazard_v2", g.owner)
                g.month = 24
                g.ordinary()
                self.assertNotIn(number, g.weights)
                self.assertIn(number + 1, g.weights)
                self.assertEqual(g.owner["money"], before)

    def test_existing_phase_three_save_quarantines_the_last_story(self):
        g = FaultGame()
        g.ordinary(1)
        g.owner["ffcs_report_phase_v2"] = 3
        g.owner["ffcs_count_misses_v2"] = 2
        for number in range(2, 15):
            g.owner[f"ffcs_seen_discovery_{number}_v1"] = True
        g.offers.clear()
        g.month = 6
        g.tick()
        g.month = 24
        g.ordinary()
        self.assertFalse(g.offers)
        self.assertEqual(g.owner["ffcs_count_exhausted_v2"], 1)
        self.assertEqual(g.owner["ffcs_count_misses_v2"], 2)


if __name__ == "__main__":
    unittest.main()
