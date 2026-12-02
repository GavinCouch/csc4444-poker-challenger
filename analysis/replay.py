"""Recreate a historical decision using only information available to the acting seat."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from statistics import median

from bot.strategy import PokerBot
from bot.tournament import TournamentBot


POLICIES = {"original": PokerBot, "tournament": TournamentBot}


def public_replay(path, target_line):
    """Find the current match prefix and the actor's own cards for one turn."""
    prefix = []
    hero = hand = None
    with path.open() as source:
        for lineno, raw in enumerate(source, 1):
            if not raw.strip():
                continue
            state = json.loads(raw)["state"]
            if prefix and state["hand_number"] < prefix[-1]["hand_number"]:
                if hero:
                    break
                prefix.clear()
            if lineno <= target_line:
                prefix.append(state)
            if lineno == target_line:
                hero = state["current_turn"]
                hand = state["hand_number"]
                if not hero:
                    raise ValueError("The selected line is not a decision.")
            if hero:
                if state["hand_number"] != hand:
                    break
                actor = next(p for p in state["players"] if p["id"] == hero)
                cards = actor["hole_cards"]
                if len(cards) == 2 and all(isinstance(c["rank"], int) for c in cards):
                    turn = deepcopy(prefix[-1])
                    for player in turn["players"]:
                        if player["id"] == hero:
                            player["hole_cards"] = cards
                        else:
                            player["hole_cards"] = [
                                {"rank": "?", "suit": "?", "label": "??"}
                                for _ in player["hole_cards"]
                            ]
                    return prefix[:-1], hero, turn
    raise ValueError("No two known hero cards for this decision in the supplied capture.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("lines", nargs="+", type=int, help="one-based decision lines")
    parser.add_argument("--seeds", default=32, type=int)
    parser.add_argument("--policy", choices=POLICIES, default="original",
                        help="Replay the original challenger (default) or the tournament policy")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    for line in args.lines:
        history, hero, turn = public_replay(args.capture, line)
        actions = Counter()
        sizes = []
        for seed in range(args.seeds):
            policy = POLICIES[args.policy](hero, seed)
            for snapshot in history:
                policy.observe(snapshot)
            policy.observe(turn)
            action = policy.decide(turn)
            actions[action["action"]] += 1
            if action["action"] in {"bet", "raise"}:
                sizes.append(action["amount"])
        sizing = (f" | street targets {min(sizes)}–{max(sizes)}, median {median(sizes):g}"
                  if sizes else "")
        print(f"Line {line}, hand {turn['hand_number']}, {turn['phase']}: {dict(actions)}{sizing}")


if __name__ == "__main__":
    main()
