# Run the CSC 4444 challenger

From the project root, use Python 3.11 or newer and a C compiler (Clang on macOS or GCC/Clang on Linux). The first launch compiles the bundled equity evaluator and caches it under `~/.cache/csc4444-poker` before joining the table.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r bot/requirements.txt
.venv/bin/python -m unittest bot.test_policy bot.test_callers bot.test_tournament evaluation.test_benchmark
.venv/bin/python -m bot gavin-challenger ws://localhost:8000/ws --name "Gavin Challenger" --seed 4444
```

Choose an unused player ID and supply the instructor’s WebSocket URL for class play. The default URL points to a local server. An instructor starts the match. Keep the bot running across hands and restarts. The server treats a disconnection during a hand as a forfeit. [Course server instructions](https://github.com/binaya07/ai-poker-server/tree/0382d601433e2ea20939ee89358300232734aca7)

## How the policy chooses a move

The bot reads its own cards, the public board, stack sizes and observed actions. It compares the expected share of the pot with the price of continuing. It samples 1,024 deals per decision or 2,048 for a costly call. Each deal assigns opponents distinct cards, completes the board, compares the best five-card hands and divides ties equally.

A player who raises or calls a wager receives a stronger range. The simulator samples candidate hands and keeps the strongest according to starting-hand quality or the board visible when the action occurred. An opponent who frequently opens gets less credit for another opening raise. The model carries preflop evidence forward and retains the most recent postflop range estimate. These are heuristic estimates from observed actions.

Sizing depends on the number of players in the pot, available chips, position and equity. Against a frequent heads-up opener, the bot can compare the value of a re-raise with calling, using a second estimate against stronger hands that might continue. A short stack prices a call using chips it can actually win. With a guaranteed first-place chip lead through the remaining blinds, the bot checks or folds to preserve that lead.

The default tournament policy also compares several postflop raise sizes against plausible sets of callers. On the last hand it calls if folding would make first place impossible. Add `--policy original` to run the earlier challenger on the same server. [Held-out comparison](../FIRST_PLACE.md)

The WebSocket client suppresses duplicate turns, honors the pause flag and clears its match memory on restart. A rejected action gets one legal check-or-fold fallback on the matching rebroadcast.
