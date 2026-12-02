"""Controlled comparison that changes how hidden pockets are drawn."""
from bot.equity import estimate
from bot.strategy import PokerBot


class UniformRanges(PokerBot):
    """Keep all action rules and opponent counters, sampling every unknown pocket uniformly."""

    @staticmethod
    def _estimate(hole, board, ranges, iterations, seed):
        return estimate(hole, board, [(10, 10, 0)] * len(ranges), iterations, seed)
