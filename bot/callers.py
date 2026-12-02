"""Compare postflop actions against the sets of opponents likely to call."""

from functools import lru_cache

from .equity import encode, estimate
from .strategy import PokerBot as EquityBot


class CallerPolicy(EquityBot):
    """Keep the original range model and price bets on flops, turns and rivers."""

    def __init__(self, player_id: str, seed: int = 0):
        self.current_equity = None
        super().__init__(player_id, seed)

    def _estimate(self, hole, board, ranges, iterations, seed):
        equity = estimate(hole, board, ranges, iterations, seed)
        # The first estimate is for existing ranges. The base strategy may make
        # another estimate for the narrower range that would call a re-raise.
        if self.current_equity is None:
            self.current_equity = equity
        return equity

    def decide(self, state):
        self.current_equity = None
        previous_choice = super().decide(state)
        if self.current_equity is None or state["phase"] not in {"FLOP", "TURN", "RIVER"}:
            return previous_choice

        me = next(p for p in state["players"] if p["id"] == self.player_id)
        opponents = [p for p in state["players"]
                     if p["id"] != self.player_id and not p["folded"] and p["hole_cards"]]
        hands_left = state["max_hands"] - state["hand_number"]

        # More than four opponents produces too many subsets. Existing all-ins
        # introduce side pots with different eligible hands at each chip level.
        # The original policy already handles both situations and the endgame.
        if (len(opponents) > 4 or hands_left <= 1 or any(p["all_in"] for p in opponents)
                or not opponents):
            return previous_choice

        bet = state["current_bet"]
        stack = me["stack"]
        ceiling = stack + me["bet"]
        if (ceiling <= bet or (self.last_acted_at
                               and bet - self.last_acted_at < state["minimum_raise"])):
            return previous_choice

        pot = state["pot"]
        big_blind = state["big_blind"]
        cost = min(stack, bet - me["bet"])
        equity = self.current_equity
        board = tuple(encode(card) for card in state["community_cards"])
        hole = tuple(encode(card) for card in me["hole_cards"])
        river = len(board) == 5

        other_leader = max(p["stack"] for p in state["players"] if p["id"] != self.player_id)
        risk = (0.12 + 0.09 * (stack >= other_leader)) * min(1.0, hands_left / 25.0)

        def chip_value(change):
            # Apply a larger adjustment when a decision puts a greater fraction
            # of the current stack at risk. Late in a match the adjustment fades.
            return change - risk * change * change / (2 * max(stack, abs(change), big_blind))

        ranges = [(self.pre_strength.get(p["id"], 10),
                   *self.post_strength.get(p["id"], (10, 0))) for p in opponents]
        common_seed = self.rng.getrandbits(64)

        @lru_cache(maxsize=None)
        def equity_when_called(callers, size_tier):
            # The same caller subset and wager tier share a sample across sizes.
            continuing = []
            for i in callers:
                preflop, postflop, street = ranges[i]
                fold_rate = self.profile[(opponents[i]["id"], False)].fold_to_bet
                extra = round((14 + 8 * size_tier) * fold_rate / max(0.35, 1 - fold_rate))
                continuing.append((preflop, max(10, postflop) + extra, len(board)))
            return estimate(hole, board, continuing, 384, common_seed)

        if cost:
            # A positive call must improve on folding, whose incremental cost is zero.
            realization = 1.0 if river else 0.87
            call_value = (equity * chip_value(pot) * realization
                          + (1 - equity) * chip_value(-cost))
            best_value = max(0.0, call_value)
            best_action = {"action": "call" if call_value > 0 else "fold"}
        else:
            realization = 1.0 if river else 0.86
            best_value = equity * chip_value(pot) * realization
            best_action = {"action": "check"}

        effective = min(ceiling, max(p["bet"] + p["stack"] for p in opponents))
        if effective <= bet:
            return best_action

        pot_after_call = pot + cost
        desired = [bet + fraction * pot_after_call for fraction in (0.43, 0.84, 1.3)]
        if effective <= 1.65 * pot_after_call or equity > 0.84:
            desired.append(effective)
        minimum = bet + state["minimum_raise"]
        targets = sorted({min(ceiling, max(minimum, round(min(effective, target))))
                          for target in desired})

        for target in targets:
            added = target - me["bet"]
            size = (target - bet) / max(pot_after_call, 1)
            size_tier = 1 if size <= 0.66 else (2 if size <= 1.15 else 3)
            folds, payments = [], []
            for opponent in opponents:
                fold_rate = self.profile[(opponent["id"], False)].fold_to_bet
                if cost and opponent["bet"] == bet:
                    fold_rate *= 0.55  # The original bettor has already shown interest.
                price = min(opponent["stack"], target - opponent["bet"]) / max(pot + added, 1)
                folds.append(min(0.90, max(0.04, fold_rate * (0.78 + 0.66 * price))))
                payments.append(min(opponent["stack"], max(0, target - opponent["bet"])))

            value = 0.0
            for mask in range(1 << len(opponents)):
                callers = []
                probability = 1.0
                for i, fold in enumerate(folds):
                    if mask & (1 << i):
                        callers.append(i)
                        probability *= 1 - fold
                    else:
                        probability *= fold
                if not callers:
                    value += probability * chip_value(pot)
                    continue

                matched = max(opponents[i]["bet"] + payments[i] for i in callers)
                loss = min(added, max(0, matched - me["bet"]))
                gain = pot + sum(payments[i] for i in callers)
                share = equity_when_called(tuple(callers), size_tier)
                realization = 1.0 if river or loss >= 0.90 * stack else 0.92
                value += probability * (share * chip_value(gain) * realization
                                        + (1 - share) * chip_value(-loss))

            # Prefer the cheaper choice unless the additional wager buys a
            # material estimated improvement relative to this pot.
            if value > best_value + max(1, 0.04 * pot):
                best_value, best_action = value, {"action": "raise", "amount": target}
        return best_action
