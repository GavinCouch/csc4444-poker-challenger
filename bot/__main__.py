"""Run the challenger as a player on the class WebSocket server."""
import argparse
import asyncio
import json
import logging

from .strategy import PokerBot, safe_action, turn_key
from .tournament import TournamentBot


async def play(ws, bot, name):
    await ws.send(json.dumps({"type": "join", "player_id": bot.player_id, "name": name}))
    sent = None
    pending = False
    retry = False
    async for raw in ws:
        packet = json.loads(raw)
        if packet["type"] == "error":
            raise RuntimeError(packet.get("message", "Server error"))
        if packet["type"] == "action_result":
            pending = False
            if not packet["payload"]["ok"]:
                logging.warning("Action rejected: %s", packet["payload"].get("error"))
                retry = True
            continue
        if packet["type"] != "state":
            continue
        state = packet["payload"]
        bot.observe(state)
        if state["hand_number"] == 0:
            sent, pending, retry = None, False, False
        if state["current_turn"] != bot.player_id or state.get("paused") or pending:
            continue
        key = turn_key(state)
        if sent == (key, "fallback") or (sent == (key, "normal") and not retry):
            continue
        use_fallback = retry and sent == (key, "normal")
        retry = False
        if use_fallback:
            action = safe_action(state, bot.player_id)
        else:
            try:
                action = bot.decide(state)
            except (ValueError, KeyError, IndexError, ArithmeticError):
                logging.exception("Decision failed on hand %s", state["hand_number"])
                action = safe_action(state, bot.player_id)
                use_fallback = True
        await ws.send(json.dumps({"type": "action", **action}))
        sent, pending = (key, "fallback" if use_fallback else "normal"), True


async def run(args):
    import websockets

    player_id = args.player_id.strip()
    if not player_id:
        raise SystemExit("A nonempty player ID is required")
    policy = TournamentBot if args.policy == "tournament" else PokerBot
    bot = policy(player_id, seed=args.seed)
    async with websockets.connect(args.url, open_timeout=10) as ws:
        print(f"Joining as {player_id}", flush=True)
        await play(ws, bot, args.name or player_id)


def main():
    parser = argparse.ArgumentParser(description="Play in the CSC 4444 class poker server.")
    parser.add_argument("player_id")
    parser.add_argument("url", nargs="?", default="ws://localhost:8000/ws")
    parser.add_argument("--policy", choices=("tournament", "original"), default="tournament",
                        help="Choose the tournament challenger or its previous release")
    parser.add_argument("--name", help="Optional display name")
    parser.add_argument("--seed", type=int, default=4444)
    try:
        asyncio.run(run(parser.parse_args()))
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
