"""Run independent, reproducible local matches using the class's PokerEngine."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import cache, partial
import hashlib
import importlib
import importlib.util
import importlib.metadata
import json
from pathlib import Path
import random
import statistics
import sys
import types
from time import perf_counter

UPSTREAM = "https://github.com/binaya07/ai-poker-server"
REVISION = "0382d601433e2ea20939ee89358300232734aca7"
TEAM_REVISIONS = {
    "team-main": ("f36b59a15245dc745a8c2c8865face88cbb7b52b",
                  "02a2e88420f8553a0f8101f0e45c202c6e145f4fc8c6ac4d3d33d115df705afc"),
    "team-v2": ("c50326c9b5601cf05f53cdbba48d714a10265fd2",
                "027dca3d8a8d99b7b45a750b3a232f057d45b3ff3dc90c6aaaddbc654d99e226"),
}
DEFAULT_CANDIDATE = "bot.tournament:TournamentBot"
FIELDS = {
    "cookoff": ("team-main", "team-v2", "tight", "loose", "pressure"),
    "nine-seat": ("team-main", "team-v2", "tight", "tight", "loose", "loose", "pressure", "caller"),
    "duel-main": ("team-main",),
    "duel-v2": ("team-v2",),
    "mixed": ("caller", "tight", "loose", "pressure", "tight"),
    "pressure": ("loose", "pressure", "pressure", "loose", "tight"),
    "selective": ("tight", "tight", "loose", "tight", "caller"),
}


class Baseline:
    """Synthetic opponents with fixed rules and no access to unrevealed cards."""

    def __init__(self, profile, player_id, seed):
        self.profile = profile
        self.player_id = player_id
        self.rng = random.Random(seed)
        self.last_round = None
        self.last_bet = 0

    def decide(self, state):
        me = next(p for p in state["players"] if p["id"] == self.player_id)
        current = state["current_bet"]
        call = current - me["bet"]
        passive = {"action": "call" if call else "check"}
        if self.profile == "caller":
            return passive
        hand = me["hole_cards"]
        board = state["community_cards"]
        hi, lo = sorted((c["rank"] for c in hand), reverse=True)
        suited = hand[0]["suit"] == hand[1]["suit"]
        if not board:
            premium = (hi == lo and hi >= 9) or (hi == 14 and lo >= 12)
            playable = hi == lo or (hi >= 12 and lo >= 9) or (suited and (hi == 14 or hi - lo <= 2))
        else:
            ranks = Counter(c["rank"] for c in hand + board)
            board_ranks = {c["rank"] for c in board}
            suits = Counter(c["suit"] for c in hand + board)
            own_pair = hi == lo or hi in board_ranks or lo in board_ranks
            groups = sorted(ranks.values(), reverse=True)
            straight_ranks = set(ranks)
            if 14 in straight_ranks:
                straight_ranks.add(1)
            sequence = max(len(straight_ranks.intersection(range(start, start + 5))) for start in range(1, 11))
            premium = groups[0] >= 3 or (own_pair and groups[:2] == [2, 2]) or sequence == 5 or max(suits.values()) >= 5
            draw = len(board) < 5 and (sequence == 4 or max(suits.values()) == 4)
            playable = premium or own_pair or draw
        loose = self.profile in {"loose", "pressure"}
        bluff = {"tight": .025, "loose": .16, "pressure": .30}[self.profile]
        max_total = me["stack"] + me["bet"]
        others_can_act = any(
            p["id"] != self.player_id and p["hole_cards"] and not p["folded"] and not p["all_in"]
            for p in state["players"]
        )
        street = (state["hand_number"], state["phase"])
        reopened = self.last_round != street or self.last_bet == 0 or current - self.last_bet >= state["minimum_raise"]
        wants_raise = premium or (playable and loose and self.rng.random() < .42) or self.rng.random() < bluff
        self.last_round, self.last_bet = street, current
        if wants_raise and others_can_act and reopened and max_total > current:
            pot = state["pot"] + call
            fraction = {"tight": .60, "loose": .85, "pressure": 1.25}[self.profile]
            target = min(max_total, current + max(state["minimum_raise"], round(pot * fraction)))
            self.last_bet = target
            return {"action": "raise", "amount": target}
        if call:
            pot_odds = min(me["stack"], call) / (state["pot"] + min(me["stack"], call))
            if playable and (premium or pot_odds < (.42 if loose else .31)):
                return passive
            if loose and pot_odds < .26 and self.rng.random() < .28:
                return passive
            return {"action": "fold"}
        return passive


@cache
def team_modules(name, checkout):
    # A separate package name lets frozen team modules keep their relative
    # imports while the candidate's own bot package remains importable.
    pkg_name = "poker_reference_" + name.replace("-", "_")
    package = types.ModuleType(pkg_name)
    package.__path__ = [str(Path(checkout) / "bot")]
    sys.modules[pkg_name] = package
    decision = importlib.import_module(pkg_name + ".decision")
    equity = importlib.import_module(pkg_name + ".equity")
    parser = importlib.import_module(pkg_name + ".state").parse_state
    # A card has 52 possible encodings. This pure conversion is cached only
    # to save CPU; every Monte Carlo sample goes through the team's evaluator.
    equity.to_treys = cache(equity.to_treys)
    return decision, equity, parser


class TeamPolicy:
    def __init__(self, name, checkout, player_id, seed):
        self.decision, self.equity, self.parse = team_modules(name, checkout)
        self.player_id = player_id
        self.rng = random.Random(seed)
        self.v2 = self.decision.PokerBot(player_id) if name == "team-v2" else None

    def observe(self, state):
        if self.v2:
            self.v2.observe(state)

    def decide(self, state):
        parsed = self.parse(state, self.player_id)
        if self.v2:
            self.decision.random = self.rng
            action, amount = self.v2.choose_action(parsed)
        else:
            self.equity.random = self.rng
            simulations = self.decision.N_SIMS_BY_PHASE[parsed.phase]
            equity = self.equity.monte_carlo_equity(parsed.hole, parsed.community,
                                                   max(parsed.opp_count, 1), simulations)
            action, amount = self.decision.choose_action(parsed, equity)
        return {"action": action, "amount": int(amount) if action == "raise" else 0}


def policy(name, player_id, seed, sources):
    if name in {"team-main", "team-v2"}:
        return TeamPolicy(name, sources[name], player_id, seed)
    if name in {"caller", "tight", "loose", "pressure"}:
        return Baseline(name, player_id, seed)
    module, cls = name.split(":")
    return getattr(importlib.import_module(module), cls)(player_id, seed=seed)


def candidate_digest(policy=DEFAULT_CANDIDATE):
    path = Path(__file__).resolve().parents[1] / "bot"
    digest = hashlib.sha256()
    names = ["strategy.py", "equity.py", "equity.c"]
    if policy == "bot.tournament:TournamentBot":
        names.extend(["callers.py", "tournament.py"])
    elif policy != "bot.strategy:PokerBot":
        return None
    for name in names:
        source = path / name
        if not source.is_file():
            return None
        digest.update(name.encode() + b"\0" + source.read_bytes() + b"\0")
    return digest.hexdigest()


def load_engine(path):
    spec = importlib.util.spec_from_file_location("official_class_poker_engine", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def play_match(module, seed, seat, entrants, max_hands, sources):
    # The upstream module uses random only for deck shuffles. Substituting a
    # private Random object leaves opponent simulation and global RNG untouched.
    module.random = random.Random(seed)
    engine = module.PokerEngine(max_hands=max_hands, max_players=len(entrants))
    players = {}
    observers = {}
    for i, entrant in enumerate(entrants):
        pid = f"seat{i}"
        engine.add_player(pid, pid)
        player = policy(entrant, pid, seed * 32 + i, sources)
        players[pid] = player
        if hasattr(player, "observe"):
            observers[pid] = player
    hero = f"seat{seat}"
    decisions = 0
    rejected = Counter()
    timed_out = Counter()
    max_seconds = 0.0
    while True:
        current = engine.current_turn
        states = {pid: engine.snapshot(pid) for pid in observers}
        for pid, observer in observers.items():
            observer.observe(states[pid])
        if engine.match_complete:
            break
        if engine.phase == "WAITING":
            engine.start_hand()
        elif engine.phase == "SHOWDOWN":
            engine.finalize_showdown()
        else:
            state = states.get(current) or engine.snapshot(current)
            start = perf_counter()
            action = players[current].decide(state)
            elapsed = perf_counter() - start
            if current == hero:
                decisions += 1
                max_seconds = max(max_seconds, elapsed)
            result = None
            if elapsed <= 5.0:
                result = engine.place_action(current, action["action"], action.get("amount", 0))
            else:
                timed_out[current] += 1
            frozen = entrants[int(current[4:])] in {"team-main", "team-v2"}
            if result is None or (not result["ok"] and frozen):
                # A rejected network action eventually times out. Apply the
                # server's check-if-free, otherwise fold rule, and count it.
                if result is not None:
                    rejected[current] += 1
                me = next(p for p in state["players"] if p["id"] == current)
                fallback = "check" if me["bet"] == state["current_bet"] else "fold"
                result = engine.place_action(current, fallback)
                engine.last_action["timeout"] = {"player": current, "action": fallback}
            if not result["ok"]:
                raise ValueError(f"Seed {seed}, seat {seat}, hand {engine.hand_number}, {current} "
                                 f"({entrants[int(current[4:])]}) chose {action}: {result['error']}")
    stacks = [p.stack for p in engine.players.values()]
    if sum(stacks) != engine.starting_stack * len(stacks):
        raise RuntimeError("Final chip totals failed conservation check")
    total = stacks[seat]
    leaders = stacks.count(max(stacks))
    return {
        "seed": seed, "seat": seat, "entrants": entrants, "final_stacks": stacks,
        "ending_chips": total, "chip_profit": total - engine.starting_stack,
        "first_share": (1.0 / leaders if total == max(stacks) else 0.0),
        "hands_at_table": engine.hands_completed, "decisions": decisions,
        "max_decision_seconds": round(max_seconds, 6),
        "hero_timeouts": timed_out[hero], "all_timeouts_by_seat": dict(timed_out),
        "hero_rejected_actions": rejected[hero], "all_rejections_by_seat": dict(rejected),
    }


def run_seed(seed, *, engine_path, field, candidate, control, max_hands, sources, only, duel=None, shuffle_opponents=False):
    module = load_engine(engine_path)
    opponents = list((duel,) if duel else FIELDS[field])
    if shuffle_opponents:
        random.Random(f"opponent-order/{seed}").shuffle(opponents)
    records = []
    for seat in range(len(opponents) + 1):
        for variant, entrant in (("candidate", candidate), ("control", control)):
            if only and variant != only:
                continue
            # Keep the same opponents in the same relative order and move the
            # full lineup clockwise so the focal player gets every initial seat.
            lineup = [entrant, *opponents]
            if seat:
                lineup = lineup[-seat:] + lineup[:-seat]
            record = play_match(module, seed, seat, lineup, max_hands, sources)
            records.append({"variant": variant, **record})
    return records


def bootstrap_interval(values):
    if len(values) < 2:
        return None
    rng = random.Random(4444)
    samples = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(5000))
    return [round(samples[i], 2) for i in (124, 4874)]


def table_standings(records):
    points, chips = {}, {}
    for record in records:
        stacks = record["final_stacks"]
        leaders = stacks.count(max(stacks))
        for entrant, stack in zip(record["entrants"], stacks):
            points.setdefault(entrant, []).append((1 / leaders) if stack == max(stacks) else 0)
            chips.setdefault(entrant, []).append(stack)
    return {name: {"seat_finishes": len(scores), "first_share_pct": round(statistics.mean(scores) * 100, 2),
                   "mean_ending_chips": round(statistics.mean(chips[name]), 2)}
            for name, scores in points.items()}


def summarize(records):
    summary = {}
    for variant in ("candidate", "control"):
        group = [r for r in records if r["variant"] == variant]
        if not group:
            continue
        first_by_seed = {}
        for record in group:
            first_by_seed.setdefault(record["seed"], []).append(record["first_share"] * 100)
        summary[variant] = {
            "sole_firsts": sum(r["first_share"] == 1 for r in group),
            "joint_firsts": sum(0 < r["first_share"] < 1 for r in group),
            "first_share_pct_seed_bootstrap_95pct": bootstrap_interval(
                [statistics.mean(credits) for credits in first_by_seed.values()]),
            "matches": len(group),
            "mean_ending_chips": round(statistics.mean(r["ending_chips"] for r in group), 2),
            "first_share_pct": round(100 * statistics.mean(r["first_share"] for r in group), 2),
            "bust_pct": round(100 * statistics.mean(r["ending_chips"] == 0 for r in group), 2),
            "five_second_timeouts": sum(r.get("hero_timeouts", 0) for r in group),
            "rejected_actions": sum(r["hero_rejected_actions"] for r in group),
            "decisions": sum(r["decisions"] for r in group),
            "max_decision_seconds": max(r["max_decision_seconds"] for r in group),
        }
    if len(summary) != 2:
        return summary
    paired = {}
    for r in records:
        paired.setdefault((r["seed"], r["seat"]), {})[r["variant"]] = r
    differences = {}
    win_differences = {}
    for (seed, _seat), pair in paired.items():
        delta = pair["candidate"]["ending_chips"] - pair["control"]["ending_chips"]
        differences.setdefault(seed, []).append(delta)
        first_delta = 100 * (pair["candidate"]["first_share"] - pair["control"]["first_share"])
        win_differences.setdefault(seed, []).append(first_delta)
    seed_means = [statistics.mean(deltas) for deltas in differences.values()]
    first_means = [statistics.mean(block) for block in win_differences.values()]
    summary["paired_first_place_gain_pp"] = round(statistics.mean(first_means), 2)
    summary["paired_first_place_gain_pp_95pct"] = bootstrap_interval(first_means)
    summary["paired_mean_chip_gain"] = round(statistics.mean(seed_means), 2)
    if len(seed_means) >= 2:
        summary["paired_chip_gain_seed_bootstrap_95pct"] = bootstrap_interval(seed_means)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True, help="Official server checkout directory")
    parser.add_argument("--team-main", type=Path, help="Frozen team main checkout")
    parser.add_argument("--team-v2", type=Path, help="Frozen team bot-v2-improvements checkout")
    parser.add_argument("--only", choices=("candidate", "control"), help="Run one variant")
    parser.add_argument("--reuse-control", type=Path, help="Match a saved control-only run to a new candidate")
    parser.add_argument("--candidate", default=DEFAULT_CANDIDATE, help="module:Class or synthetic profile")
    parser.add_argument("--control", default="tight", help="Replacement policy for the same seat and deck stream")
    field_args = parser.add_mutually_exclusive_group()
    field_args.add_argument("--field", choices=FIELDS, default="mixed")
    field_args.add_argument("--duel", metavar="module:Class", help="Compare candidate with another bot, swapping seats")
    parser.add_argument("--seed", type=int, default=8100, help="First integer deck seed")
    parser.add_argument("--seeds", type=int, default=8, help="Independent deck seeds, one rotation per seat")
    parser.add_argument("--shuffle-opponents", action="store_true",
                        help="Permute the opponent order once per seed before rotating seats")
    parser.add_argument("--hands", type=int, default=100, help="Match hand cap (official default 100)")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--output", type=Path, help="Save per-match records and summary as JSON")
    args = parser.parse_args()
    if min(args.seeds, args.hands, args.jobs) < 1:
        parser.error("--seeds, --hands, and --jobs must be positive")
    engine_path = args.engine.resolve() / "app" / "engine.py"
    if not engine_path.is_file():
        parser.error(f"Expected official engine at {engine_path}")
    if args.duel:
        if args.reuse_control or args.only == "control":
            parser.error("--duel compares the two entrants directly; remove control-only or saved-control options")
        if args.duel not in {"team-main", "team-v2", "caller", "tight", "loose", "pressure"} and ":" not in args.duel:
            parser.error("--duel expects module:Class or a built-in policy name")
        args.only = "candidate"
    field_name = "duel" if args.duel else args.field
    opponents = (args.duel,) if args.duel else FIELDS[args.field]
    sources = {name: path.resolve() for name, path in (("team-main", args.team_main), ("team-v2", args.team_v2)) if path}
    needed = set(opponents)
    if args.only != "control":
        needed.add(args.candidate)
    if args.only != "candidate" and not args.reuse_control:
        needed.add(args.control)
    for name in needed & {"team-main", "team-v2"}:
        if name not in sources or not (sources[name] / "bot" / "decision.py").is_file():
            parser.error(f"Pass --{name} PATH pointing at the team source checkout")
        digest = hashlib.sha256()
        for source in sorted((sources[name] / "bot").glob("*.py")):
            digest.update(source.name.encode() + b"\0" + source.read_bytes() + b"\0")
        if digest.hexdigest() != TEAM_REVISIONS[name][1]:
            parser.error(f"{name} source differs from tested revision {TEAM_REVISIONS[name][0]}")
    policy_hash = candidate_digest(args.candidate) if args.only != "control" else None
    engine_hash = hashlib.sha256(engine_path.read_bytes()).hexdigest()
    cached = []
    if args.reuse_control:
        if args.only:
            parser.error("--only and --reuse-control cannot be combined")
        previous = json.loads(args.reuse_control.read_text())
        expected = (field_name, args.control, args.seed, args.seeds, args.hands, engine_hash)
        actual = (previous["field"], previous["control"], previous["first_seed"], previous["seeds"],
                  previous["settings"]["max_hands"], previous["engine_sha256"])
        if expected != actual or args.shuffle_opponents != previous["settings"].get("shuffle_opponents", False):
            parser.error("Saved control differs in field, control, seed range, hand cap, or engine")
        cached = [r for r in previous["matches"] if r["variant"] == "control"]
        slots = {(r["seed"], r["seat"]) for r in cached}
        expected_slots = {(seed, seat) for seed in range(args.seed, args.seed + args.seeds)
                          for seat in range(len(opponents) + 1)}
        if slots != expected_slots or len(cached) != len(slots):
            parser.error("Saved controls are incomplete")
    runner = partial(run_seed, engine_path=engine_path, field=args.field, candidate=args.candidate,
                     control=args.control, max_hands=args.hands, sources=sources,
                     only="candidate" if args.reuse_control else args.only, duel=args.duel,
                     shuffle_opponents=args.shuffle_opponents)
    seeds = range(args.seed, args.seed + args.seeds)
    if args.jobs == 1:
        blocks = list(map(runner, seeds))
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            blocks = list(pool.map(runner, seeds))
    records = [record for block in blocks for record in block] + cached
    if policy_hash and candidate_digest(args.candidate) != policy_hash:
        raise RuntimeError("Candidate code changed during this run; rerun from the intended revision")
    result = {
        "candidate_source_sha256": policy_hash,
        "python_version": sys.version.split()[0],
        "treys_version": (importlib.metadata.version("treys") if needed & TEAM_REVISIONS.keys() else None),
        "upstream": UPSTREAM, "reference_revision": REVISION,
        "engine_sha256": engine_hash,
        "team_revisions": {name: TEAM_REVISIONS[name][0] for name in
                           (set(opponents) | {args.candidate, args.control}) & TEAM_REVISIONS.keys()},
        "field": field_name, "opponents": opponents, "candidate": args.candidate,
        "control": args.control, "first_seed": args.seed, "seeds": args.seeds,
        "settings": {"shuffle_opponents": args.shuffle_opponents, "max_hands": args.hands, "starting_stack": 1000, "small_blind": 10, "big_blind": 20},
        "summary": summarize(records), "matches": records,
        "candidate_table_standings": table_standings([r for r in records if r["variant"] == "candidate"]),
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
