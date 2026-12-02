from unittest import TestCase
from unittest.mock import patch

from .callers import CallerPolicy
from .strategy import PokerBot
from .test_policy import cards, seat, state


def river_state():
    table = state()
    table.update(phase="RIVER", community_cards=cards("2h 6s Td Jc Kh"),
                 pot=100, current_bet=0, small_blind=10)
    for player in table["players"]:
        player.update(stack=950, bet=0)
    return table


class CallerPolicyTests(TestCase):
    def test_value_bet_depends_on_the_hands_that_call(self):
        # Hold current equity fixed. Only the equity conditional on being
        # called changes between the two otherwise identical decisions.
        for called_equity, expected in ((0.0, {"action": "check"}),
                                       (1.0, {"action": "raise", "amount": 130})):
            with self.subTest(called_equity=called_equity):
                def sample(hole, board, ranges, iterations, seed):
                    return called_equity if iterations == 384 else 0.74

                with patch("bot.callers.estimate", side_effect=sample):
                    self.assertEqual(CallerPolicy("hero").decide(river_state()), expected)

    def test_two_possible_callers_are_priced_separately_and_together(self):
        table = river_state()
        table["players"].append(seat("third", "8s 9s", 950, 0))
        bot = CallerPolicy("hero")
        subsets = set()
        seeds = set()

        def sample(hole, board, ranges, iterations, seed):
            if iterations == 384:
                subsets.add(tuple(preflop for preflop, _, _ in ranges))
                seeds.add(seed)
                self.assertTrue(all(post > 10 and street == 5 for _, post, street in ranges))
            return 0.61

        # Initialize the hand before supplying its accumulated range evidence.
        bot.observe(table)
        bot.pre_strength = {"villain": 16, "third": 32}
        with patch("bot.callers.estimate", side_effect=sample):
            bot.decide(table)
        self.assertEqual(subsets, {(16,), (32,), (16, 32)})
        self.assertEqual(len(seeds), 1)

    def test_existing_all_in_and_large_field_use_original_policy(self):
        three_way = river_state()
        three_way["players"].append(seat("short", "9d 9s", 0, 0))
        six_way = river_state()
        for i, labels in enumerate(("9d 9s", "8d 8h", "7d 7c", "5s 5h")):
            six_way["players"].append(seat(f"seat-{i}", labels, 950, 0))

        for table in (three_way, six_way):
            with self.subTest(seats=len(table["players"])):
                original = PokerBot("hero", seed=178)
                caller = CallerPolicy("hero", seed=178)
                self.assertEqual(caller.decide(table), original.decide(table))
                self.assertEqual(caller.rng.getstate(), original.rng.getstate())
