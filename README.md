# CSC 4444 Texas Hold’em challenger

A Python tournament player for the CSC 4444 WebSocket server. It estimates showdown equity against opponent ranges, prices calls using the pot it can win, and protects a chip lead when the remaining blinds cannot erase it. A C99 Monte Carlo kernel runs locally.

The current player won **91 of 288 six-player tournaments** on fresh deals. Matin’s V2 was second with **69** on the same tables. In 108 nine-player tournaments, the current player won **26**, followed by V2 with **24**. The previous challenger won **86/288** and **29/108** when it took the same seat in separate matches. Both paired comparisons have intervals that include zero. These are offline results on the course engine. [First-place study and match data](FIRST_PLACE.md)

The released tournament bot also beat Indigo’s original **75–21** in direct heads-up play, with both players taking each starting seat on 48 fresh deck seeds. [Algorithm comparison, class hand and results](INDIGO_COMPARISON.md)

## Run the player

Use Python 3.11 or newer on macOS or Linux and a C99 compiler such as Clang or GCC. Run these commands in the repository root. The first invocation compiles the bundled kernel **before** opening the WebSocket. Later runs reuse the binary for the current source and architecture.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m bot gavin-challenger ws://localhost:8000/ws --seed 4444
```

The URL above connects to a server already running on your own computer. To play at a different table, supply the WebSocket URL from its host and choose a distinct player ID. The server operator starts the table. The challenger observes broadcasts and sends an action when its seat has the turn. Use the [official server instructions](https://github.com/binaya07/ai-poker-server/tree/0382d601433e2ea20939ee89358300232734aca7) to start a local server.

## Reproduce a comparison

The [tournament guide](evaluation/README.md) gives the exact engine and opponent revisions, setup commands, table compositions, and a two-seat command for comparing another bot. The [experiment record](EXPERIMENTS.md) records the policy changes and results. Per-match records reside in [evaluation/results](evaluation/results/).

The current entry is `bot.tournament.TournamentBot(player_id, seed)`. The previous release is available with `--policy original`. Call `observe(state)` on broadcasts. Call `decide(state)` on the player’s turn to receive a dictionary such as `{"action": "call"}` or `{"action": "raise", "amount": 120}`. A raise amount is the total contribution for that betting street.

## How the policy works

1. **Learn from public actions.** The [strategy](bot/strategy.py) tracks opponent calls, raises and folds using successive snapshots. It keeps preflop and postflop evidence separate and starts estimates with pseudocounts to limit overreaction to a few hands.
2. **Estimate a share of the pot.** The [evaluator](bot/equity.c) proposes private pockets from the unseen deck, preferring stronger possibilities when public betting supports a tighter range. It evaluates a postflop wager on the community cards present at that wager. It removes sampled cards before dealing the runout, scores seven-card hands and credits each co-winner an equal share.
3. **Decide how much to risk.** For a call costing `C`, with `P` eligible chips in the pot, the direct break-even equity is `C / (P + C)`. The bot adds a margin when later betting can prevent it from realizing all its equity. It also considers position, stack limits, the minimum legal raise and the likelihood opponents will fold.
4. **Use the tournament rules.** At the fixed hand limit, the largest final stack wins. The player checks or folds when even losing all remaining compulsory blinds would preserve first. With two players left it budgets the exact alternating blinds when their order is known. On the last hand it calls a wager when folding would mathematically rule out first. The rule assumes a fixed field, fixed blinds and no rebuys.
5. **Estimate who would call a bet.** Against up to four live opponents, the [postflop model](bot/callers.py) prices each bet size against every possible set of callers. It estimates the chance they continue, the chips they could match and its equity against those continuing ranges. If another player is already all-in, it uses the original side-pot handling.

## Check and replay

```sh
.venv/bin/python -m unittest bot.test_policy bot.test_callers bot.test_tournament evaluation.test_benchmark
.venv/bin/python -m analysis.analyze_matches /path/to/public-table.jsonl --player YOUR_SEAT --hands 58
.venv/bin/python -m analysis.replay /path/to/public-table.jsonl 634 --seeds 32 --policy tournament
```

For a replay, pass the one-based line of an actual decision in your own capture. The replay rebuilds prior public action history and uses the acting seat’s own cards when the capture later reveals them. The target snapshot contains no opponent faces or later board cards. Replays compare choices at a fixed decision, even if a new policy would have folded earlier. The repository contains the analysis tools and generated tournament records. Class captures stay with the team.

## Project credits

The team proposed Monte Carlo equity with pot odds. Indigo’s [original bot](https://github.com/MatinEsmaeili00/CSC4444GroupProject/tree/13d33224bc0cc42d0a9e635e253f8632495fb670) and Matin’s [simulator and V2 bot](https://github.com/MatinEsmaeili00/poker-simulator/tree/c50326c9b5601cf05f53cdbba48d714a10265fd2) provide independent comparisons. Gavin Couch initiated this separate challenger and used Codex to develop its implementation, replay tools, evaluation and documentation.
