# Tournament development and evaluation

The objective is to finish with the largest stack at the official table’s hand cap or after the other players bust. We used the same course engine for hand progression, action validation, chip accounting and showdown. The tests below use synthetic chips and local matches. They measure performance against the opponents named in each experiment.

## Development record

| Step | Evidence or decision | What changed |
| --- | --- | --- |
| 1. Establish the reference | The original team bot estimates equity against uniform pockets using Treys and compares it with pot odds. | Freeze the original production policy and a second, independently developed V2. Check source fingerprints before running either comparison. |
| 2. Inspect historical decisions | In public captures, some costly flop calls committed chips that a shorter stack or a guaranteed chip lead made important to preserve. Some strong river bets were paid. | Build a turn replay that reconstructs only the acting player's pocket. Bound the forced blinds remaining before considering a discretionary wager. |
| 3. Implement the challenger | A random hand is a poor model of some opponents who just made a large raise. Multiple live opponents and split pots change the expected return. | Sample opponent ranges from public actions, then finish the board with unseen cards. Divide ties by the actual number of winners and limit the pot to eligible chips for short-stack calls. |
| 4. Test the protocol | The server expects total street targets, may rebroadcast a turn, and times out after five seconds by default. | Clamp raises to legal targets. Suppress duplicate sends and give a rejected decision one check-or-fold fallback. Compile the equity kernel before connecting. |
| 5. Compare development policies | The initial candidate won 13/32 direct matches against V2. Separating opening raises from re-raises alone yielded 12/32. | Add an estimate for the opponent's range conditional on calling a re-raise, selective small blind steals, and occasional checks with strong hands against an aggressive opponent. This version won 17/32 against V2. |
| 6. Freeze before confirmation | On development tables the refined candidate won 34/72 mixed and 21/48 pressure matches, versus 35/72 and 21/48 before the adjustment. | Freeze the policy, use fresh deck seeds for the final runs and retain all seat-level records. |
| 7. Isolate the effect of ranges | Multiway results alone cannot attribute gains to any one policy feature. | Replace both range-aware equity calls with uniform draws while retaining observations, betting rules, sample budgets and lead protection. Compare matched seeds and initial seats. |

Development selected a policy. The measurements below use separate seeds. The simulator V2 and the original policy use their own production logic. Each synthetic player sees only its own private snapshot and public actions.

## Held-out results

| Experiment | Challenger firsts | Comparison firsts | Difference in mean final chips (95% interval) |
| --- | ---: | ---: | ---: |
| Six players, mixed field vs original | 66/144 | 36/144 | +672 [+235, +1,136] |
| Six players, pressure field vs original | 40/144 | 29/144 | +94 [−480, +649] |
| Six players, mixed field vs V2 | 66/144 | 51/144 | +141 [−390, +675] |
| Mixed field, range model vs uniform ablation | 66/144 | 37/144 | +813 [+520, +1,128] |
| Pressure field, range model vs uniform ablation | 40/144 | 49/144 | −342 [−676, −22] |

Each six-player comparison replaces the focal player and preserves the starting seat, five opponents, and deck seed. The shared challenger observations in the mixed-field rows describe the same 144 matches. Each field uses 24 seeds and six seat rotations. Intervals come from 5,000 bootstrap resamples of whole seeds. The initial stacks are 1,000 with fixed blinds of 10/20 and a 100-hand cap. Exact point estimates and intervals are in the JSON files.

In direct duels the challenger won **39/48** against the original (81.3%, seed-bootstrap interval 68.8–93.8%) and **26/48** against V2 (54.2%, interval 39.6–68.8%). Each opponent played the challenger in both initial seats on 24 seeds. V2 remains competitive. Class-wide ranking requires the tournament against the full class field.

In the direct six-player cook-off, all three team implementations shared a table with the tight, loose and pressure baselines. V2 finished first 23 times in 72 matches and averaged 1,810 ending chips. The challenger won 22 and averaged 1,454. The tight, loose, original and pressure players won 10, 8, 5 and 4. These 12 independent seeds with six seat rotations left the two newer bots one first-place finish apart.

The pressure ablation points to a specific limitation. Discounting weak hands after a large bet improved the mixed-table result. Against the lineup with two frequent overbettors, the uniform-draw version won more often and accumulated more chips. After reviewing this result, we tested two separate attempts to widen estimated ranges after repeated pot-sized or larger wagers. On development seeds, they won 15/48 and 13/48 pressure matches versus the frozen policy’s 21/48. Neither change entered the release.

## Replay the two challengers on class decisions

The replay compares the original challenger (`--policy original`, the replay default) and its tournament successor (`--policy tournament`). Across the two team-supplied captures, 186 snapshots showed the selected seat to act. Its own pocket could be recovered at 102 distinct turns in 24 hands of the 667-snapshot capture. The 2,593-snapshot capture contained eight turns for the same exact seat ID, with no recoverable pocket. Seats with other IDs were excluded.

Each policy received the same observed public history, the board at that turn and the acting seat’s own two cards. We ran seeds 0–31 at each eligible turn. In 3,264 paired choices, the policies selected different action types 857 times and the same action with a different raise target 322 times. The remaining 2,085 choices matched exactly. A repeated seed measures simulation variability at a fixed decision. Showdown visibility selects which turns can be reconstructed, and a changed action could alter the rest of the hand. These counts cannot estimate tournament winnings.

| Small-capture decision | Original challenger, 32 seeds | Tournament successor, 32 seeds |
| --- | --- | --- |
| Hand 57 river, line 626, pot 816 | Raised 32 times, street target 741–798 | Checked 31 times and raised once to 351 |
| Hand 58 flop and turn, lines 634 and 637 | Folded at both turns on every seed | Folded at both turns on every seed |
| Hand 61 flop and turn, lines 663 and 665 | Folded at both turns on every seed | Folded at both turns on every seed |

The historical player bet 612 at line 626 and an opponent called. This gives one observed outcome for the historical size. Each replay starts at the observed decision, including turns that a replayed policy would have folded before reaching. To reproduce these five decisions with the privately held 667-snapshot capture, run both commands from the project root.

```sh
.venv/bin/python -m analysis.replay /path/to/smaller-capture.jsonl 626 634 637 663 665 --seeds 32 --policy original
.venv/bin/python -m analysis.replay /path/to/smaller-capture.jsonl 626 634 637 663 665 --seeds 32 --policy tournament
```

## Reproduce the held-out runs

Follow the [environment setup](evaluation/README.md) for the three pinned checkouts. Run the commands below from this project root. The JSON records include the seed, seat, entrants, final stacks, decision counts, rejected actions, and local timing for every match. Differences in wall-clock time are expected.

```sh
PY=.venv/bin/python
ENGINE=../class-poker-server
INDIGO=../team-poker-simulator
MATIN=../team-poker-v2

"$PY" -m evaluation.benchmark --candidate bot.strategy:PokerBot --engine "$ENGINE" --team-main "$INDIGO" --control team-main --field mixed --seed 19000 --seeds 24 --jobs 4 --output evaluation/results/mixed.json
"$PY" -m evaluation.benchmark --candidate bot.strategy:PokerBot --engine "$ENGINE" --team-main "$INDIGO" --control team-main --field pressure --seed 20000 --seeds 24 --jobs 4 --output evaluation/results/pressure.json
"$PY" -m evaluation.benchmark --candidate bot.strategy:PokerBot --engine "$ENGINE" --team-v2 "$MATIN" --control team-v2 --field mixed --seed 19000 --seeds 24 --jobs 4 --output evaluation/results/mixed-v2.json
"$PY" -m evaluation.benchmark --candidate bot.strategy:PokerBot --engine "$ENGINE" --team-main "$INDIGO" --only candidate --field duel-main --seed 21000 --seeds 24 --jobs 4 --output evaluation/results/duel-indigo.json
"$PY" -m evaluation.benchmark --candidate bot.strategy:PokerBot --engine "$ENGINE" --team-v2 "$MATIN" --only candidate --field duel-v2 --seed 22000 --seeds 24 --jobs 4 --output evaluation/results/duel-v2.json
"$PY" -m evaluation.benchmark --candidate bot.strategy:PokerBot --engine "$ENGINE" --team-main "$INDIGO" --team-v2 "$MATIN" --only candidate --field cookoff --seed 23000 --seeds 12 --jobs 4 --output evaluation/results/cookoff.json
"$PY" -m evaluation.benchmark --candidate bot.strategy:PokerBot --engine "$ENGINE" --control evaluation.ablations:UniformRanges --field mixed --seed 19000 --seeds 24 --jobs 4 --output evaluation/results/ablation-mixed.json
"$PY" -m evaluation.benchmark --candidate bot.strategy:PokerBot --engine "$ENGINE" --control evaluation.ablations:UniformRanges --field pressure --seed 20000 --seeds 24 --jobs 4 --output evaluation/results/ablation-pressure.json
```

## Implementation checks

Unit tests cover wheel straights, full-house ordering, a three-way board tie, lead protection, action reopening after a short all-in, and a single WebSocket fallback. With the pinned official server checkout available, the harness also checks that identical policies receive identical outcomes in each seat and that an invalid candidate action stops evaluation.

```sh
CSC4444_ENGINE=../class-poker-server .venv/bin/python -m unittest bot.test_policy evaluation.test_benchmark
```

Across 456 distinct candidate matches in the held-out suite, all 36,967 candidate actions passed validation and met the five-second deadline. The slowest measured policy call was 38.4 ms on the test machine. Timing excludes the network and one-time compilation.

A separate 4,000-showdown comparison matched the official evaluator on every win, loss and tie. Two normal client processes played over loopback WebSockets against the official server through two consecutive four-hand matches and a restart.
