"""Exercise country report pacing through the production queue and event scripts."""
from copy import deepcopy
import unittest

from check_discoveries import COOLDOWN, FLEXIBLE, MINIMUM, PENDING, Game, env, sponsor


def finish(game, count=1):
    states = []
    for _ in range(count):
        state = env.holding(env.region(), game.owner, modifiers=[], people=0)
        game.register(state)
        game.complete(state)
        states.append(state)
    return states


def after_answer():
    game = Game()
    game.ordinary(1)
    game.choose()
    game.draw = None
    return game


def pulse(game, month):
    game.month = month
    game.local.clear()
    game.scopes.clear()
    game.tick()


class DiscoveryPacingTests(unittest.TestCase):
    def test_immediate_ai_answer_closes_the_round_and_does_not_count_as_a_miss(self):
        class ImmediateAI(Game):
            def branch(self, state, body):
                for key, value in super().branch(state, body):
                    yield key, value
                    if key == "trigger_event" and self.offers:
                        # Answer before control returns to the random draw.
                        previous = self.scopes, self.local
                        self.choose()
                        self.scopes, self.local = previous

        game = ImmediateAI()
        game.owner["is_ai"] = True
        finish(game, 10)
        for month in range(49):
            pulse(game, month)
            self.assertFalse(game.offers)
            self.assertEqual(game.owner["ffcs_count_answered_v2"], min(4, 1 + month // 12))
        self.assertEqual(game.owner["ffcs_count_attempts_v2"], 4)
        self.assertNotIn("ffcs_count_failed_rolls_v2", game.owner)

    def test_ten_completions_with_immediate_hits_and_reloads(self):
        game = Game()
        finish(game, 10)
        received = []
        for month in range(49):
            if month in (11, 12, 24, 36, 47, 48):
                game = deepcopy(game)
            pulse(game, month)
            if game.offers:
                self.assertEqual(len(game.offers), 1)
                received.append(month)
                game.choose()
                self.assertEqual(game.owner[COOLDOWN], month + 18)
                self.assertEqual(game.owner[MINIMUM], month + 12)
            if month == 47:
                self.assertNotIn("ffcs_count_expired_v2", game.owner)
        self.assertEqual(received, [0, 12, 24, 36])
        self.assertEqual(game.owner["ffcs_count_expired_v2"], 6)
        self.assertEqual(game.owner["ffcs_count_attempts_v2"], 4)
        self.assertNotIn("ffcs_slot_0_region_v2", game.owner)

    def test_two_completed_unlock_but_one_left_returns_to_eighteen(self):
        game = after_answer()
        finish(game, 2)
        for month in (1, 11):
            pulse(game, month)
            self.assertFalse(game.offers)
        pulse(game, 12)
        self.assertEqual(len(game.offers), 1)
        game.choose()
        for month in (18, 24, 29):
            pulse(game, month)
            self.assertFalse(game.offers)
        pulse(game, 30)
        self.assertEqual(len(game.offers), 1)

    def test_new_completion_can_unlock_at_month_seventeen_without_reordering(self):
        game = after_answer()
        game.month = 1
        state = env.holding(env.region(), game.owner, modifiers=[], people=0)
        game.register(state)
        game.month = 2
        finish(game)
        for month in (12, 16):
            pulse(game, month)
            self.assertFalse(game.offers)  # one live and one complete
        game.month = 17
        finish(game)
        pulse(game, 17)
        self.assertEqual(game.owner["ffcs_report_project_v2"], 2)
        self.assertIs(game.offers[0][2]["scope:ffcs_discovery_region"], state["state_region"])

    def test_merges_losses_and_exhausted_regions_do_not_count(self):
        for case in ("merged", "lost", "exhausted"):
            with self.subTest(case=case):
                game = after_answer()
                state, = finish(game)
                deadline = game.owner["ffcs_slot_0_until_v2"]
                game.month = 8
                if case == "merged":
                    game.register(state)
                    game.complete(state)
                    self.assertEqual(game.owner["ffcs_count_merged_v2"], 1)
                else:
                    other, = finish(game)
                    if case == "lost":
                        other["owner"] = sponsor()
                    else:
                        for i in range(1, 15):
                            game.owner[f"ffcs_seen_discovery_{i}_v1"] = True
                        state["state_region"]["ffpa_env_war_ruins_v1"] = 0
                pulse(game, 12)
                self.assertFalse(game.offers)
                self.assertEqual(game.owner["ffcs_count_attempts_v2"], 1)
                self.assertEqual(game.owner["ffcs_slot_0_until_v2"], deadline)
                if case == "exhausted":
                    other["state_region"]["ffpa_env_war_scarred_v1"] = 0
                    pulse(game, 13)
                else:
                    pulse(game, 18)
                self.assertEqual(len(game.offers), 1)

    def test_expiry_precedes_early_draw_and_does_not_refresh_on_merge(self):
        game = Game()
        state, = finish(game)
        game.month = 35
        game.register(state)
        game.complete(state)
        last = deepcopy(game)
        pulse(last, 47)
        self.assertEqual(last.owner["ffcs_report_project_v2"], 1)
        # A separate answer at month 36 places the next early check at the deadline.
        game.month = 36
        game.run(game.owner, ["ffcs_start_report_cooldown_v3", "=", "yes"])
        game.month = 47
        finish(game)
        pulse(game, 48)
        self.assertEqual(game.owner["ffcs_count_expired_v2"], 1)
        self.assertFalse(game.offers)
        pulse(game, 54)
        self.assertEqual(game.owner["ffcs_report_project_v2"], 3)

    def test_early_misses_continue_after_count_drops_and_keep_guarantee(self):
        game = after_answer()
        finish(game, 2)
        retry = deepcopy(game)
        game.rolls = [85, 20]
        pulse(game, 12)
        self.assertEqual(game.owner["ffcs_count_failed_rolls_v2"], 1)
        self.assertEqual(game.owner["ffcs_count_misses_v2"], 1)
        self.assertEqual(len(game.offers), 1)
        retry.rolls = [40, 99]
        pulse(retry, 12)
        self.assertEqual(retry.owner["ffcs_count_misses_v2"], 2)
        self.assertEqual(retry.owner[COOLDOWN], 18)
        retry.month = 13
        finish(retry)
        pulse(retry, 17)
        self.assertFalse(retry.offers)
        retry.roll = 99
        pulse(retry, 18)
        self.assertEqual(retry.owner["ffcs_count_guaranteed_v2"], 1)
        self.assertEqual(len(retry.offers), 1)

    def test_early_dispatch_holds_one_lock_and_dates_from_timeout(self):
        game = after_answer()
        finish(game, 5)
        game.rolls = [99, 99]
        pulse(game, 12)
        self.assertEqual(game.owner["ffcs_count_guaranteed_v2"], 1)
        game = deepcopy(game)
        pulse(game, 17)
        self.assertEqual(len(game.offers), 1)
        self.assertIn(PENDING, game.owner)
        pulse(game, 18)
        self.assertEqual(game.owner["ffcs_count_timed_out_v2"], 1)
        self.assertEqual(game.owner[COOLDOWN], 36)
        self.assertNotIn(PENDING, game.owner)
        game.choose()  # stale window
        pulse(game, 29)
        self.assertFalse(game.offers)
        pulse(game, 30)
        self.assertEqual(len(game.offers), 1)

    def test_old_save_keeps_fixed_cooldown_and_stored_deadline(self):
        game = Game()
        game.owner[COOLDOWN] = 18
        finish(game, 3)
        for slot in range(3):
            game.owner[f"ffcs_slot_{slot}_until_v2"] = game.value(game.owner, "ffcs_calendar_v2") + 24
        pulse(game, 12)
        self.assertFalse(game.offers)
        pulse(game, 18)
        game.choose()
        self.assertIn(FLEXIBLE, game.owner)
        pulse(game, 23)
        self.assertNotIn("ffcs_count_expired_v2", game.owner)
        pulse(game, 24)
        self.assertEqual(game.owner["ffcs_count_expired_v2"], 2)

    def test_early_dispatch_failure_retries_once_and_preserves_the_old_deadline(self):
        game = after_answer()
        finish(game, 2)
        game.owner["ffcs_count_misses_v2"] = 2
        game.block = True
        pulse(game, 12)
        pulse(game, 13)
        pulse(game, 14)
        self.assertEqual(len(game.blocked), 2)
        self.assertEqual(game.owner["ffcs_count_undelivered_v2"], 1)
        self.assertEqual(game.owner["ffcs_count_misses_v2"], 2)
        self.assertEqual(game.owner[COOLDOWN], 18)
        self.assertNotIn(PENDING, game.owner)
        game.block = False
        pulse(game, 17)
        self.assertFalse(game.offers)
        pulse(game, 18)
        self.assertEqual(len(game.offers), 1)
        self.assertEqual(game.owner["ffcs_count_guaranteed_v2"], 2)

    def test_sparse_tail_slots_and_a_landmark_during_cooldown(self):
        game = after_answer()
        states = finish(game, 10)
        for state in states[:8]:
            state["owner"] = sponsor()
        game.month = 11
        game.landmark()
        game.choose()
        self.assertEqual(game.site["ffcs_lm_phase_v2"], 4)
        self.assertEqual(game.owner[MINIMUM], 12)
        self.assertEqual(game.owner[COOLDOWN], 18)
        pulse(game, 12)
        self.assertEqual(game.owner["ffcs_count_lost_v2"], 8)
        self.assertEqual(len(game.offers), 1)
        self.assertIn(game.owner["ffcs_report_project_v2"], (10, 11))

    def test_interrupted_payment_restarts_both_timers_at_cleanup(self):
        game = Game()
        game.ordinary(1)
        game.owner["ffcs_report_phase_v2"] = 3
        game.offers.clear()
        game.draw = None
        finish(game, 2)
        pulse(game, 6)
        self.assertEqual(game.owner[COOLDOWN], 24)
        self.assertEqual(game.owner[MINIMUM], 18)
        pulse(game, 17)
        self.assertFalse(game.offers)
        pulse(game, 18)
        self.assertEqual(len(game.offers), 1)
        self.assertNotEqual(game.owner["ffcs_report_id_v2"], 1)


if __name__ == "__main__":
    unittest.main()
