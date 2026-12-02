import asyncio
import json
import unittest

from . import equity
from .__main__ import play
from .strategy import PokerBot


def cards(labels):
    return [{"rank": "23456789TJQKA".index(label[0]) + 2,
             "suit": equity.SUITS["cdhs".index(label[1])]} for label in labels.split()]


def seat(pid, labels, stack, bet):
    return {"id": pid, "stack": stack, "bet": bet, "all_in": not stack, "folded": False,
            "connected": True, "hole_cards": cards(labels), "profit_loss": 0}


def state():
    return {"hand_number": 1, "max_hands": 100, "phase": "PREFLOP", "current_turn": "hero",
            "last_action": {"type": "deal"}, "pot": 30, "current_bet": 20, "minimum_raise": 20,
            "dealer": "hero", "big_blind_player": "villain", "small_blind": 10, "big_blind": 20,
            "starting_stack": 1000, "community_cards": [],
            "players": [seat("hero", "Ah Ac", 990, 10), seat("villain", "3d 4c", 980, 20)]}


class PolicyTests(unittest.TestCase):
    def test_three_way_board_plays(self):
        board = list(map(equity.encode, cards("Ts Js Qs Ks As")))
        hole = list(map(equity.encode, cards("Ac Ad")))
        self.assertAlmostEqual(equity.estimate(hole, board, [(10, 10, 0)] * 2, 64, 7), 1 / 3)

    def test_wheel_and_double_trips(self):
        def rank(labels):
            cs = list(map(equity.encode, cards(labels)))
            return equity.kernel().hand_rank(equity.array(cs[2:]), 5, *cs[:2])
        self.assertLess(rank("Ac 2h 3s 4d 5c 9d Kh"), rank("2c 3h 4s 5d 6c 9d Kh"))
        self.assertGreater(rank("As Ah Ac 3d 3s 3h Kd"), rank("Ks Kh Kc Ad As Qd 3d"))

    def test_no_raise_on_unopened_short_all_in(self):
        s = state()
        s["players"][0].update(stack=980, bet=20)
        s["players"][1].update(stack=0, bet=35, profit_loss=-965, all_in=True)
        s["players"].append(seat("other", "5h 6s", 980, 20))
        s["current_bet"], s["pot"] = 35, 75
        bot = PokerBot("hero")
        bot.observe(s)
        bot.last_acted_at = 20
        self.assertEqual(bot.decide(s)["action"], "call")

    def test_guaranteed_lead(self):
        s = state()
        s.update(hand_number=58, phase="FLOP", pot=600, current_bet=500, minimum_raise=500,
                 community_cards=cards("Qs Ts 5h"))
        s["players"] = [seat("hero", "3d 5c", 4085, 0), seat("villain", "Ac Kc", 1315, 500)]
        self.assertEqual(PokerBot("hero").decide(s), {"action": "fold"})

    def test_client_one_safe_retry(self):
        class Socket:
            def __init__(self, packets):
                self.packets = iter(packets)
                self.out = []

            async def send(self, raw):
                self.out.append(json.loads(raw))

            def __aiter__(self):
                return self

            async def __anext__(self):
                packet = next(self.packets, None)
                if packet is None:
                    raise StopAsyncIteration
                return json.dumps(packet)

        update = {"type": "state", "payload": state()}
        rejection = {"type": "action_result", "payload": {"ok": False, "error": "rejected"}}
        socket = Socket([update, update, rejection, update, rejection, update])
        asyncio.run(play(socket, PokerBot("hero"), "test"))
        self.assertEqual([p["type"] for p in socket.out], ["join", "action", "action"])
        self.assertEqual(socket.out[-1]["action"], "fold")


if __name__ == "__main__":
    unittest.main()
