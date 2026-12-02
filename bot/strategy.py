"""Poker decisions from the official player's private snapshot and public action history."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import random

from .equity import encode, estimate, kernel


@dataclass
class Tendencies:
    decisions: int = 0
    raises: int = 0
    opens: int = 0
    open_chances: int = 0
    reraises: int = 0
    faced: int = 0
    folds: int = 0

    @property
    def aggression(self):
        return (self.raises + 2) / (self.decisions + 9)

    @property
    def fold_to_bet(self):
        return (self.folds + 2) / (self.faced + 5)


def turn_key(s):
    return (s["hand_number"], s["phase"], s["current_turn"], s["current_bet"],
            s["pot"], tuple((p["id"], p["stack"], p["bet"], p["folded"], p["all_in"])
                            for p in s["players"]))


def safe_action(state, player_id):
    me = next(p for p in state["players"] if p["id"] == player_id)
    return {"action": "check" if me["bet"] == state["current_bet"] else "fold"}


class PokerBot:
    _estimate = staticmethod(estimate)

    def __init__(self, player_id: str, seed: int = 0):
        kernel()  # Build/load before joining the table so it never consumes a turn.
        self.player_id = player_id
        self.rng = random.Random(seed)
        self.profile = defaultdict(Tendencies)
        self.previous = self.last_key = None
        self._new_hand()

    def _new_hand(self):
        self.pre_strength = {}
        self.post_strength = {}
        self.last_acted_at = None

    def observe(self, state):
        key = turn_key(state)
        if key == self.last_key:
            return
        prev = self.previous
        self.previous, self.last_key = state, key
        if prev is None or state["hand_number"] != prev["hand_number"]:
            if prev and state["hand_number"] < prev["hand_number"]:
                self.profile.clear()
            self._new_hand()
            return
        event = state.get("last_action") or {}
        actor = prev["current_turn"]
        if actor is not None:
            kind = event.get("type") if event.get("player") == actor else None
            # The server replaces the winning fold with an immediate payout.
            if kind is None and event.get("type") == "payout":
                seat = next((p for p in state["players"] if p["id"] == actor), None)
                kind = "fold" if seat and seat["folded"] else None
            if kind in {"raise", "call", "check", "fold"}:
                self._observe_action(prev, actor, kind, event)
        if prev["phase"] != state["phase"]:
            self.last_acted_at = None

    def _observe_action(self, state, actor, kind, event):
        betting = state["current_bet"]
        if actor == self.player_id:
            self.last_acted_at = event.get("target", betting)
            return
        seat = next(p for p in state["players"] if p["id"] == actor)
        preflop = state["phase"] == "PREFLOP"
        stats = self.profile[(actor, preflop)]
        due = max(0, betting - seat["bet"])
        # A limp/fold facing the unraised big blind differs from facing a raise.
        facing_wager = due > 0 and (not preflop or betting > state["big_blind"])
        stats.open_chances += int(not facing_wager)
        stats.opens += int(not facing_wager and kind == "raise")
        stats.reraises += int(facing_wager and kind == "raise")
        stats.decisions += 1
        stats.raises += int(kind == "raise")
        stats.faced += int(facing_wager)
        stats.folds += int(facing_wager and kind == "fold")
        if kind not in {"raise", "call"}:
            return
        bet_size = max(0, event.get("target", betting) - betting)
        fraction = max(due, bet_size) / max(state["pot"] + due, state["big_blind"])
        heads_up = sum(bool(p["hole_cards"]) and not p["folded"] for p in state["players"]) == 2
        # A habitual opener can have nearly any hand. Re-raising a bet can be
        # far more selective; estimate these frequencies separately.
        if facing_wager:
            frequency = (stats.reraises + 1.5) / (stats.faced + 8)
        else:
            frequency = (stats.opens + 3) / (stats.open_chances + 7)
        if preflop:
            if kind == "raise":
                prior = self.pre_strength.get(actor, 10)
                narrow = (0.50 + 0.20 * min(fraction, 2)) / (stats.aggression + 0.045)
                if heads_up:
                    narrow = (1 / frequency - 1) * (0.68 if facing_wager else 0.65)
                    if facing_wager and betting >= 6 * state["big_blind"]:
                        narrow *= 1.3
                value = 10 + round(10 * narrow) + max(0, prior - 10) // 2
            else:
                value = 20 if facing_wager else 13
            self.pre_strength[actor] = min(110, max(value, self.pre_strength.get(actor, 10)))
        else:
            # Narrow a range using the public board on the street of the action.
            if kind == "raise":
                narrow = (0.38 + 0.33 * min(fraction, 2)) / (stats.aggression + 0.055)
                if heads_up:
                    narrow = (1 / frequency - 1) * (0.65 + 0.25 * min(fraction, 2))
                value = 10 + round(10 * narrow)
            else:
                value = 13 + round(14 * min(fraction, 1.2))
            previous = self.post_strength.get(actor)
            board_size = len(state["community_cards"])
            if previous and previous[1] == board_size:
                value = max(previous[0], value)
            self.post_strength[actor] = (min(100, value), board_size)

    def decide(self, state):
        self.observe(state)
        me = next(p for p in state["players"] if p["id"] == self.player_id)
        foes = [p for p in state["players"] if p["id"] != self.player_id
                and p["connected"] and not p["folded"] and p["hole_cards"]]
        blind, betting, pot = state["big_blind"], state["current_bet"], state["pot"]
        cost = min(me["stack"], max(0, betting - me["bet"]))
        fallback = safe_action(state, self.player_id)
        hands_left = state["max_hands"] - state["hand_number"]
        other_stacks = sum(p["stack"] for p in state["players"] if p["id"] != self.player_id)
        # Even if the other stacks combine and every remaining blind is lost,
        # first place is guaranteed by preserving this much capital.
        if not foes or me["stack"] > other_stacks + pot + 2 * hands_left * blind:
            return fallback
        cap = me["stack"] + me["bet"]
        can_raise = (cap > betting and any(not p["all_in"] for p in foes)
                     and (not self.last_acted_at
                          or betting - self.last_acted_at >= state["minimum_raise"]))

        def raise_to(target):
            target = min(cap, max(betting + state["minimum_raise"], round(target)))
            return {"action": "raise", "amount": target}

        if (hands_left == 0 and len(foes) == 1
                and all(p["stack"] == 0 or not p["folded"] for p in state["players"])):
            rival = foes[0]
            # At closing heads-up the goal is the higher final stack. If taking
            # the current pot is insufficient, induce the necessary extra wager.
            if can_raise and me["stack"] + pot <= rival["stack"]:
                extra = (rival["stack"] - me["stack"] - pot) // 2 + 1
                return raise_to(max(betting + blind, rival["bet"] + extra))
            if cost and me["stack"] < rival["stack"] + pot:
                return {"action": "call"}

        hole = [encode(c) for c in me["hole_cards"]]
        board = [encode(c) for c in state["community_cards"]]
        ranges = [(self.pre_strength.get(p["id"], 10),
                   *self.post_strength.get(p["id"], (10, 0))) for p in foes]
        iterations = 2048 if cost >= max(4 * blind, me["stack"] * 0.18) else 1024
        eq = self._estimate(hole, board, ranges, iterations, self.rng.getrandbits(64))
        # A short stack cannot win chips another player committed above its cap.
        start = state["starting_stack"]
        hero_total = start + me["profit_loss"] - me["stack"] + cost
        over_cap = sum(max(0, start + p["profit_loss"] - p["stack"] - hero_total)
                       for p in state["players"] if p["id"] != self.player_id)
        eligible = max(0, pot - over_cap)
        price = cost / max(1, eligible + cost)
        n = len(foes) + 1
        fair = 1 / n
        passive = {"action": "call" if cost else "check"}
        # Postflop position, in clockwise order starting left of the dealer.
        order = [p["id"] for p in state["players"]]
        button = order.index(state["dealer"])
        live = {p["id"] for p in foes} | {self.player_id}
        seats = [p for p in order[button + 1:] + order[:button + 1] if p in live]
        position = seats.index(self.player_id) / max(1, n - 1)
        preflop = not board
        fold_chance = 1.0
        for p in foes:
            fold_chance *= (0.0 if p["all_in"]
                            else self.profile[(p["id"], preflop)].fold_to_bet)

        if n == 2:
            rival = foes[0]
            tendency = self.profile[(rival["id"], preflop)]
            open_rate = (tendency.opens + 3) / (tendency.open_chances + 7)
            if can_raise and preflop and betting > blind and betting <= 5 * blind:
                # Against a player who opens very wide, price both a substantial
                # re-raise and direct showdown. Folds win the existing pot;
                # called raises face a stronger sample of starting hands.
                if open_rate > 0.63 and tendency.open_chances >= 3:
                    fold = min(0.78, max(0.2, tendency.fold_to_bet))
                    pre, _, _ = ranges[0]
                    eq_called = self._estimate(hole, board, [(min(110, pre + round(23 * fold)), 10, 0)],
                                         1024, self.rng.getrandbits(64))
                    max_target = min(cap, rival["bet"] + rival["stack"])
                    targets = [min(max_target, max(3.2 * betting, betting + eligible))]
                    if max_target <= 32 * blind or eq_called > 0.60:
                        targets.append(max_target)
                    best_ev = max(0, 0.89 * eq * (eligible + cost) - cost)
                    best_target = None
                    for target in targets:
                        if target <= betting:
                            continue
                        added, matched = target - me["bet"], target - rival["bet"]
                        ev = fold * eligible + (1 - fold) * (
                            eq_called * (eligible + added + matched) - added)
                        if ev > best_ev + 0.04 * eligible:
                            best_ev, best_target = ev, target
                    if best_target is not None:
                        return raise_to(best_target)
            if can_raise and preflop and betting <= blind and position == 1:
                # When a big blind almost always attacks a limp but folds often
                # to an open, take the first raise with a lower-cost total.
                if (tendency.faced >= 3 and tendency.fold_to_bet > 0.43
                        and open_rate > 0.65 and eq > 0.32):
                    return raise_to(2.25 * blind)
            if can_raise and board and not cost and tendency.open_chances >= 3:
                if open_rate > 0.68 and position == 0 and eq > 0.59:
                    return passive     # induce a bet from the frequent opener
                if (tendency.faced >= 3 and tendency.fold_to_bet > 0.47
                        and eq < 0.53 and self.rng.random() < 0.67):
                    return raise_to(0.42 * eligible)
        if preflop and betting <= blind:
            # The blind is cheap, but limping marginal hands from early position
            # often buys no flop after the other seats raise.
            open_eq = fair + (0.09 - 0.105 * position) / (n ** 0.35)
            if fold_chance > 0.56:
                open_eq -= 0.055
            if can_raise and eq >= open_eq:
                limpers = sum(p["bet"] >= blind and p["id"] != state["big_blind_player"] for p in foes)
                size = 2.65 + 0.85 * limpers + (0.5 if n > 2 else 0.0)
                return raise_to(size * blind)
            if not cost:
                return passive
            playable = eq >= fair * (0.80 + 0.12 * (1 - position))
            return passive if playable and eq >= price + 0.015 else fallback

        # Incomplete boards and early position reduce equity realization.
        # Tiny prices require less margin. Expensive calls need stronger evidence.
        margin = 0.012 + (0.04 if len(board) < 5 else 0.0) * (1 - 0.5 * position)
        if not board:
            margin += 0.025
        if cost < blind:
            margin *= 0.5
        if n == 2 and board and cost:
            # A call against a pot-sized automatic continuation bet often
            # realizes nearly all equity. The river has no realization penalty.
            aggressor = self.profile[(foes[0]["id"], False)]
            if aggressor.opens >= 3 and (aggressor.opens + 3) / (aggressor.open_chances + 7) > 0.6:
                margin = 0.0 if len(board) == 5 else margin * 0.35
        if cost and eq < price + margin:
            return fallback
        if not can_raise:
            return passive

        if cost:
            cutoff = (0.64 if n == 2 else fair + 0.27) if not board else (
                0.73 if n == 2 else fair + 0.32)
            if n == 2 and preflop and betting <= 4 * blind:
                opponent = self.profile[(foes[0]["id"], True)]
                open_rate = (opponent.opens + 3) / (opponent.open_chances + 7)
                cutoff -= 0.11 * max(0, (open_rate - 0.36) / 0.64)
            if eq >= cutoff and eq >= price + 0.17:
                fraction = min(1.12, 0.66 + max(0, eq - cutoff) * 1.8)
                return raise_to(betting + fraction * (eligible + cost))
            return passive

        cutoff = 0.555 if n == 2 else fair + 0.17
        if eq > cutoff:
            fraction = min(1.12, 0.42 + 1.7 * (eq - cutoff))
            return raise_to(max(blind, fraction * eligible))
        # Selective small-pot steals against opponents observed to release.
        if (len(foes) <= 2 and fold_chance > 0.34 and position > 0.5
                and self.rng.random() < min(0.60, fold_chance - 0.12)):
            return raise_to(max(blind, 0.40 * eligible))
        return passive
