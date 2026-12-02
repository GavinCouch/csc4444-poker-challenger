"""First-place decisions for the class engine's fixed-stack, fixed-blind match."""
from .callers import CallerPolicy
from .strategy import safe_action


class TournamentBot(CallerPolicy):
    """Price postflop actions against callers, and check the standings at the hand limit."""

    def decide(self, state):
        self.observe(state)
        me = next(p for p in state["players"] if p["id"] == self.player_id)
        rivals = [p for p in state["players"] if p["id"] != self.player_id
                  and (p["stack"] > 0 or (p["hole_cards"] and not p["folded"]))]
        remaining = state["max_hands"] - state["hand_number"]

        if len(rivals) == 1:
            # With two players left, each pair of hands costs at most both blinds.
            # The previous big blind posts the small blind next. If it has left
            # the game, allow for the larger blind on an unmatched final hand.
            small, big = state["small_blind"], state["big_blind"]
            next_blind = small if state["big_blind_player"] == self.player_id else big
            blind_budget = (remaining // 2) * (small + big) + (remaining % 2) * next_blind
            if me["stack"] - blind_budget > rivals[0]["stack"] + state["pot"] + blind_budget:
                return safe_action(state, self.player_id)

        action = super().decide(state)
        if remaining == 0 and rivals and action["action"] == "fold":
            # Folding fixes our final stack. If even an equal division of every
            # other chip beats it, some rival must finish ahead. A folded rival
            # already above our stack gives the same guarantee independently.
            rival_chips = state["pot"] + sum(p["stack"] for p in rivals)
            cannot_place = (rival_chips > len(rivals) * me["stack"]
                            or any(p["folded"] and p["stack"] > me["stack"] for p in rivals))
            if cannot_place:
                return {"action": "call"}
        return action
