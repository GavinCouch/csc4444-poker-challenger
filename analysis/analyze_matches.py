"""Summarize public poker table snapshots for one exact server player ID.

Example:
    python3 analysis/analyze_matches.py ~/Downloads/match_data.jsonl \
        ~/Downloads/match_data.jsonl-2 --hands 57 58 61

Each input starts a separate capture. A drop in hand number starts a new
segment. Without a match identifier this rule cannot detect every restart.
"""

import argparse
import json
from collections import Counter
from pathlib import Path


def segments(path):
    rows = []
    with path.open() as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            state = json.loads(line)["state"]
            if rows and state["hand_number"] < rows[-1][1]["hand_number"]:
                yield rows
                rows = []
            rows.append((line_number, state))
    if rows:
        yield rows


def seat(state, player_id):
    return next((p for p in state["players"] if p["id"] == player_id), None)


def labels(cards):
    return " ".join(card["label"] for card in cards) or "—"


def summarize(rows, player_id, selected):
    first, last = rows[0][1], rows[-1][1]
    print(f"  {len(rows)} snapshots, hands {first['hand_number']}–{last['hand_number']}")
    player = seat(last, player_id)
    if player:
        print(f"  Last snapshot: match_complete={last['match_complete']}, "
              f"hands_played={player['hands_played']}, stack={player['stack']}, "
              f"profit_loss={player['profit_loss']:+d}")
    elif not any(seat(state, player_id) for _, state in rows):
        print("  Player absent throughout this segment.")
        return
    else:
        print("  Player absent in last snapshot.")

    actions = Counter()
    unpaired = 0
    for (_, before), (line, after) in zip(rows, rows[1:]):
        action = after.get("last_action") or {}
        same_hand = before["hand_number"] == after["hand_number"]
        if not same_hand or before["current_turn"] != player_id:
            if action.get("player") == player_id:
                unpaired += 1
            continue
        player = seat(before, player_id)
        if player is None:
            continue
        cost = min(player["stack"], max(0, before["current_bet"] - player["bet"]))
        kind = action["type"] if action.get("player") == player_id else "unattributed"
        street = before["phase"]
        actions[street, bool(cost), kind] += 1
        if before["hand_number"] in selected:
            price = cost / (before["pot"] + cost) if cost else 0
            detail = f", chips added={action['amount']}" if kind in ("raise", "call") else ""
            print(f"  L{line} hand {before['hand_number']} {street}: "
                  f"board={labels(before['community_cards'])}, pot={before['pot']}, "
                  f"call cost={cost}, price={price:.2%}, action={kind}{detail}")
    for street in ("PREFLOP", "FLOP", "TURN", "RIVER"):
        for facing_bet in (False, True):
            counts = {kind: n for (phase, priced, kind), n in sorted(actions.items())
                      if phase == street and priced == facing_bet}
            if counts:
                print(f"  {street} {'facing a bet' if facing_bet else 'free to check'}: "
                      + ", ".join(f"{kind}={n}" for kind, n in counts.items()))
    print(f"  Actor-labelled snapshots without adjacent matching turn: {unpaired}")

    for line, state in rows:
        if state["hand_number"] not in selected or state["phase"] != "SHOWDOWN":
            continue
        if not seat(state, player_id):
            continue
        visible = [f"{p['id']} {labels(p['hole_cards'])}" for p in state["players"]
                   if p["hole_cards"] and all(c["label"] != "??" for c in p["hole_cards"])]
        payout = state.get("last_action") or {}
        if visible and payout.get("type") == "payout":
            print(f"  L{line} showdown hand {state['hand_number']}: "
                  f"board={labels(state['community_cards'])}, {', '.join(visible)}, "
                  f"pot={payout['pot']}, winners={', '.join(payout['winners'])}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--player", default="group-2")
    parser.add_argument("--hands", type=int, nargs="*", default=[])
    args = parser.parse_args()
    for path in args.files:
        for index, rows in enumerate(segments(path), 1):
            print(f"{path.name}, segment {index} (input lines {rows[0][0]}–{rows[-1][0]})")
            summarize(rows, args.player, set(args.hands))


if __name__ == "__main__":
    main()
