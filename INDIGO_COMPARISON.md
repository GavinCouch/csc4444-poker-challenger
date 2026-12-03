# Gavin’s tournament bot and Indigo’s original Monte Carlo bot

Gavin’s released tournament bot beat Indigo’s base version **75–21** in a fresh heads-up test on the course engine. Both bots use Monte Carlo simulation to estimate equity, the share of the pot their cards expect to win. The main differences are which opponent cards they sample and how they turn that estimate into a bet.

## How they decide

| Decision | Indigo’s original | Gavin’s tournament bot |
| --- | --- | --- |
| What might the opponents hold? | Draws opponent cards uniformly from the unseen deck and deals the rest of the board. Runs 3,000 trials before the flop and on the flop, then 2,000 on the turn and river. | Uses public calls, folds, raises and bet sizes to weight plausible hands. For example, a big raise from a player who seldom raises makes stronger holdings more likely in the simulation. |
| Is a bet worth calling or raising? | Compares equity with the price to call. Facing a bet, it folds when it falls more than five percentage points short. On a free action it can open a bet with more than 70% equity. | After the flop, it usually compares a check or call with several raise sizes. For each size it estimates who folds, who calls, how many chips each caller can match, and its equity against the hands likely to call. The model can compare all caller combinations up to four live opponents. |
| How does the hand limit change play? | Its action rule uses the current hand’s pot odds and equity thresholds. | Before risking chips, it checks whether the lead can survive every remaining blind. On the final hand, if folding would make first mathematically impossible, it will call a wager. |

The caller model assumes opponents decide independently whether to fold. A player who calls with weaker hands than the model expects can make the bot miss a profitable value bet. The head-to-head result measures the whole policy. It cannot tell us how many wins each individual change caused. [Indigo’s equity sampler](https://github.com/MatinEsmaeili00/CSC4444GroupProject/blob/13d33224bc0cc42d0a9e635e253f8632495fb670/bot/equity.py) · [Indigo’s action rules](https://github.com/MatinEsmaeili00/CSC4444GroupProject/blob/13d33224bc0cc42d0a9e635e253f8632495fb670/bot/decision.py) · [Gavin’s range model](bot/strategy.py) · [Bet sizing](bot/callers.py) · [Endgame rules](bot/tournament.py)

## One decision from class

On hand 58, holding 3♦ 5♣ on Q♠ T♠ 5♥, the player faced a 500-chip call with 600 in the pot. Indigo estimated about 54% equity against a random hand, above the immediate call price of 45.5%. Its base policy called on all 32 replay seeds.

Gavin’s bot folded on all 32. There were two players left and 42 future hands. Even if the leader lost the current pot and paid every remaining blind, its 4,085 chips would fall only to 3,455. The opponent could reach at most 2,545. Folding already secured first under the fixed tournament rules. Both policies saw only the acting player’s cards and the public state. This reconstructs one decision from the team’s December 1 capture.

## Tournament results

| Field | Gavin’s first-place finishes | Indigo’s first-place finishes | Other entrants’ first-place finishes |
| --- | ---: | ---: | ---: |
| Heads-up, 96 tournaments | 75 (78.1%) | 21 (21.9%) | — |
| Six players, 288 tournaments | 91 (31.6%) | 22 (7.6%) | 175 |

The direct test used 48 fresh deck seeds (48200–48247), each played once from each starting seat. Gavin won 35 of 48 from one seat and 40 of 48 from the other. Resampling whole seed pairs gives a 95% interval of 70.8% to 85.4% for its win rate in this matchup. Both players started with 1,000 chips, blinds were 10/20, and each tournament lasted up to 100 hands. Neither bot had a rejected action or a timeout. The six-player figures come from an earlier study in which both bots played at the same tables. [Heads-up match data](evaluation/results/duel-indigo-tournament.json) · [Six-player match data](evaluation/results/first-place-six.json)

![Comparison slide for the group presentation](evaluation/figures/indigo-comparison.png)

## Repeat the heads-up test

Use the pinned checkouts in the [benchmark setup](evaluation/README.md), then run the following from the challenger repository.

```sh
.venv/bin/python -m evaluation.benchmark --engine ../class-poker-server \
  --team-main ../team-poker-simulator --field duel-main --only candidate \
  --candidate bot.tournament:TournamentBot --seed 48200 --seeds 48 \
  --hands 100 --jobs 4 --output duel-indigo-tournament.json
```
