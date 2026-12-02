# First-place follow-up

The primary outcome is the share of tournaments in which the player finishes with the most chips. Each sole winner earns one first, and each player tied for the lead earns an equal fraction. The initial six-player study put V2 one first-place finish ahead of the original challenger. Its 72 matches and the earlier mixed-field data informed development for this follow-up.

## Evaluation plan

Freeze one trial policy from development play before opening its confirmation results. Test it against the released challenger in separate, matched tournaments. In each pair, only the focal player changes. The five opponents are Indigo’s original, Matin’s V2, a tight player, a loose aggressor, and a frequent overbettor. The official engine deals the cards and judges each action.

* Primary field: 48 fresh seeds, 46200 through 46247. Shuffle opponent order independently for each seed and rotate the table through all six starting seats. This gives 288 tournaments per version.
* Larger field: 12 fresh seeds, 47000 through 47011, with nine rotations each. Add a second tight player, a second loose aggressor and a check/caller. A class capture showed nine active seats at some deals. This synthetic lineup tests that table size.
* Compare first-place percentages at matched seats. Average the differences within each seed. Resample whole seeds 5,000 times for an approximate 95% interval on that difference. Rank individual entrants by first-place credit in the primary trial table. Report mean ending chips as a secondary outcome.
* Promote the challenger variant if it leads the primary table, improves on the previous release’s first-place share there, and produces legal actions inside the timeout. Use the nine-seat result to describe how the choice transfers. Closeness or a confidence interval crossing zero limits the strength of a ranking claim.

## Results and tournament choice

**Use the tournament challenger for the six-seat class-style table.** It won 91 of 288 held-out tournaments, 22 more than the runner-up, Matin’s V2. The previous challenger won 86 when substituted into the focal seat in separate matches. Across the two field sizes, the trial made 33,842 decisions with zero rejected actions and zero five-second timeouts. Its slowest measured policy call took 6.43 ms locally. These results meet the promotion criteria above.

| Field | Trial wins | Previous wins in matched games | Trial change in first-place share | 95% paired interval | Mean ending chips, trial / previous |
| --- | ---: | ---: | ---: | ---: | ---: |
| Six seats, 288 per policy | 91 (31.60%) | 86 (29.86%) | +1.74 percentage points | −4.17 to +7.64 | 1,348 / 1,335 |
| Nine seats, 108 per policy | 26 (24.07%) | 29 (26.85%) | −2.78 percentage points | −12.04 to +5.56 | 1,604 / 2,013 |

Both intervals include zero. The six-seat results favor the trial, and the nine-seat comparison favors its predecessor. The official class tournament uses its own entrants and deals.

| Rank on the six-seat trial table | Entrant | Outright firsts | Share |
| ---: | --- | ---: | ---: |
| 1 | Tournament challenger | 91 | 31.6% |
| 2 | Matin’s V2 | 69 | 24.0% |
| =3 | Loose aggressor | 36 | 12.5% |
| =3 | Overbettor | 36 | 12.5% |
| 5 | Tight player | 34 | 11.8% |
| 6 | Indigo’s original | 22 | 7.6% |

Each tournament in that table had a sole winner. The trial also led its nine-seat field with 26 wins to V2’s 24. When the previous challenger took its place, the previous challenger led V2 by 29 wins to 28. The two loose players and two tight players in this larger field each use their respective style’s fixed rules. [Six-seat match records](evaluation/results/first-place-six.json) · [Nine-seat match records](evaluation/results/first-place-nine.json)

![First-place standings across 288 six-seat tournaments](evaluation/figures/01-six-seat-standings.png)

![Paired first-place change for the two field sizes](evaluation/figures/02-paired-first-place.png)

[Chart data and intervals (CSV)](evaluation/figures/first-place-summary.csv)

## What changed in the trial

On each postflop turn, the player estimates who is likely to call each legal bet size. It tries raises of roughly 43%, 84% and 130% of the pot after calling, plus an effective all-in when appropriate. It prices each subset of callers using the chips they can contribute, an equity estimate against their continuing ranges, and a penalty for risking a large part of its stack. The model treats fold decisions as independent and approximates future betting. With an existing all-in or more than four live opponents, the original policy handles the action.

The bot also checks the standings before taking unnecessary risks. With only two players left, it budgets alternating small and big blinds. On the last hand it calls a wager if folding would mathematically eliminate its chance at first. Unit tests cover both thresholds. Three live clients using the default, explicit tournament and original policies completed two 12-hand local matches across an official-server restart.

Bigger value raises, stricter calls, a draw-based range adjustment and alternatives to the bet-sizing rule did not consistently improve first-place counts in development. On seeds 3000–3015 the trial won 36 of 96 tournaments against the previous release’s 32 in matched games. A second development block (7000–7011) favored the earlier release, 31 to 24. The table above uses separate, untouched seeds. The evaluation plan was recorded at `0c84f74` and the trial code at `56d8f0c` before reading the confirmation results.

## Reproduce both fields

Follow the [evaluation setup](evaluation/README.md) to obtain the pinned engine, team bot and V2 checkouts. From the challenger repository run the following commands. Each command runs both policies in separate tournaments and saves per-match final stacks, entrants, seats, decision counts and timing.

```sh
.venv/bin/python -m evaluation.benchmark --engine ../class-poker-server \
  --team-main ../team-poker-simulator --team-v2 ../team-poker-v2 \
  --candidate bot.tournament:TournamentBot --control bot.strategy:PokerBot \
  --field cookoff --shuffle-opponents --seed 46200 --seeds 48 --jobs 4 --output first-place-six.json

.venv/bin/python -m evaluation.benchmark --engine ../class-poker-server \
  --team-main ../team-poker-simulator --team-v2 ../team-poker-v2 \
  --candidate bot.tournament:TournamentBot --control bot.strategy:PokerBot \
  --field nine-seat --shuffle-opponents --seed 47000 --seeds 12 --jobs 4 --output first-place-nine.json
```
