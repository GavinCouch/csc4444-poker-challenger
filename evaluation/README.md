# Tournament evaluation

The harness uses the course server’s own `PokerEngine` for every deal, action, showdown and payout. Run the commands from the project root with Python 3.11 or newer. The two external repositories are read-only inputs. The frozen Indigo comparison needs Treys.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install treys==0.1.8
git clone https://github.com/binaya07/ai-poker-server ../class-poker-server
git -C ../class-poker-server checkout --detach 0382d601433e2ea20939ee89358300232734aca7
git clone https://github.com/MatinEsmaeili00/poker-simulator ../team-poker-simulator
git -C ../team-poker-simulator checkout --detach f36b59a15245dc745a8c2c8865face88cbb7b52b
git -C ../team-poker-simulator worktree add --detach ../team-poker-v2 c50326c9b5601cf05f53cdbba48d714a10265fd2
```

To reproduce the original challenger’s development comparison with Indigo in the same six-player setting, run the following command. Each receives the same starting seat against the same five opponents in a separate match, and the experiment rotates the table through all six seats. Each integer seed supplies a new deck stream. The two paths can diverge after a different action or elimination. Reproducing a control run with `--only control` and then passing its file with `--reuse-control FILE` saves computation when iterating on a candidate.

```sh
.venv/bin/python -m evaluation.benchmark --engine ../class-poker-server \
  --candidate bot.strategy:PokerBot --team-main ../team-poker-simulator --control team-main --field mixed \
  --seed 8100 --seeds 12 --hands 100 --jobs 4 --output evaluation/results/development-mixed.json
```

For direct heads-up play, use `--field duel-main --only candidate --team-main ../team-poker-simulator`, or `--field duel-v2 --only candidate --team-v2 ../team-poker-v2`. Each seed then generates two matches with seats reversed. For six-player stress tests, `pressure` has two loose aggressors, two overbetting aggressors, and one tight player. The mixed field has a check/caller, two tight players, one loose aggressor, and one overbetting aggressor. These are synthetic opponents, each acting on legal private snapshots with deterministic seat-specific randomness.

All matches start at 1,000 chips with fixed 10/20 blinds and end at the hand cap or when one stack remains. The highest final stack wins. The report includes final chip totals, a split first-place credit for joint leads, busts, decision time and rejected actions. A candidate rejection aborts the run. An invalid frozen team action receives the server’s timeout fallback and is counted. Decision timings measure the policy call on the local machine. Seed-level bootstrap intervals resample whole deck seeds so six correlated rotations do not count as six independent observations.

The `team-main` control uses the team’s original parser, equity estimator and decision code at its full 3,000/3,000/2,000/2,000 street budgets. The policy source in that commit matches the [Indi’s-Monte team branch](https://github.com/MatinEsmaeili00/CSC4444GroupProject/tree/13d33224bc0cc42d0a9e635e253f8632495fb670). The harness caches the conversion of the 52 card identities and supplies the original sampler with a dedicated RNG per seat. The V2 comparison uses its own production range model with every broadcast available to it. Source fingerprints guard both team comparisons.

## Try another group bot

Put a teammate’s Python module on the project import path. Its class should accept `(player_id, seed=0)` and expose `decide(state)`, returning a server action dictionary. An optional `observe(state)` receives broadcasts between turns. For example, this command pits the candidate against `teammate.PokerBot` on 24 new deck seeds. Each player takes each initial seat once per seed, for 48 heads-up matches.

```sh
.venv/bin/python -m evaluation.benchmark --engine ../class-poker-server \
  --duel teammate:PokerBot --seed 31000 --seeds 24 --jobs 4 --output evaluation/results/teammate.json
```

The `cookoff` field seats all three real team policies with one tight, one loose-aggressive and one overbetting baseline. Run it with `--only candidate --field cookoff --team-main ../team-poker-simulator --team-v2 ../team-poker-v2`. The output’s `candidate_table_standings` lists the first-place credit and mean final chips for every entrant. The command for the fixed holdout suite and the exact seed ranges are recorded with the results.

To verify matched-deal consistency and rejected-action handling, run `CSC4444_ENGINE=../class-poker-server .venv/bin/python -m unittest evaluation.test_benchmark`. A decision taking more than five seconds receives the official check-or-fold fallback.

## Held-out suite

The recorded experiments used CPython 3.14.7 and Treys 0.1.8 for both frozen team baselines. Use the same engine checkout and `--hands 100` for every row. The candidate was developed with distinct seeds in the 8100–8415 range. Each row below identifies the rest of the command after `.venv/bin/python -m evaluation.benchmark --engine ../class-poker-server --candidate bot.strategy:PokerBot`. This selects the original challenger that generated the recorded results. Add `--jobs 4 --output PATH` to keep individual-match records.

| Comparison | Command arguments |
| --- | --- |
| Mixed six-player vs Indigo | `--field mixed --control team-main --team-main ../team-poker-simulator --seed 19000 --seeds 24` |
| Pressure six-player vs Indigo | `--field pressure --control team-main --team-main ../team-poker-simulator --seed 20000 --seeds 24` |
| Mixed six-player vs V2 | `--field mixed --control team-v2 --team-v2 ../team-poker-v2 --seed 19000 --seeds 24` |
| Direct vs Indigo | `--field duel-main --only candidate --team-main ../team-poker-simulator --seed 21000 --seeds 24` |
| Direct vs V2 | `--field duel-v2 --only candidate --team-v2 ../team-poker-v2 --seed 22000 --seeds 24` |
| Three real team policies together | `--field cookoff --only candidate --team-main ../team-poker-simulator --team-v2 ../team-poker-v2 --seed 23000 --seeds 12` |
