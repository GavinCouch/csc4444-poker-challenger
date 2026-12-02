from unittest import TestCase
from unittest.mock import patch

from .strategy import PokerBot
from .test_policy import seat, state
from .tournament import TournamentBot


class TournamentTests(TestCase):
    def test_alternating_blinds_lock_lead_at_an_odd_hand_boundary(self):
        s = state()
        s.update(hand_number=97, small_blind=10, big_blind_player="hero", pot=100)
        # Next three blinds cost 10+20+10. The two possible blind orders differ by 10 chips.
        s["players"][0].update(stack=1091, bet=0)
        s["players"][1].update(stack=909, bet=20)
        with patch.object(PokerBot, "decide", return_value={"action": "call"}):
            self.assertEqual(TournamentBot("hero").decide(s), {"action": "fold"})
            s["big_blind_player"] = "villain"
            self.assertEqual(TournamentBot("hero").decide(s), {"action": "call"})

    def test_last_hand_preserves_possible_ties(self):
        s = state()
        s.update(hand_number=100, small_blind=10, pot=60)
        s["players"][0].update(stack=1000)
        s["players"][1].update(stack=950)
        s["players"].append(seat("third", "Kd Qc", 990, 20))
        with patch.object(PokerBot, "decide", return_value={"action": "fold"}):
            self.assertEqual(TournamentBot("hero").decide(s), {"action": "fold"})
            s["pot"] += 1
            self.assertEqual(TournamentBot("hero").decide(s), {"action": "call"})

    def test_folded_leader_already_beats_our_stack(self):
        s = state()
        s.update(hand_number=100, small_blind=10, pot=40)
        s["players"][0].update(stack=1200)
        s["players"][1].update(stack=600)
        s["players"].append(dict(seat("third", "4s 2d", 1250, 0), folded=True))
        with patch.object(PokerBot, "decide", return_value={"action": "fold"}):
            self.assertEqual(TournamentBot("hero").decide(s), {"action": "call"})
            s["hand_number"] -= 1
            self.assertEqual(TournamentBot("hero").decide(s), {"action": "fold"})
