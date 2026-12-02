import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from evaluation.benchmark import Baseline, run_seed, summarize


@skipUnless(os.environ.get("CSC4444_ENGINE"), "Set CSC4444_ENGINE to the official server checkout")
class MatchedDeckTest(TestCase):
    def test_identical_policies_have_identical_outcomes_in_each_seat(self):
        records = run_seed(
            77, engine_path=Path(os.environ["CSC4444_ENGINE"]) / "app" / "engine.py",
            field="mixed", candidate="loose", control="loose", max_hands=10, sources={}, only=None,
            shuffle_opponents=True,
        )
        self.assertEqual(len(records), 12)
        for a, b in zip(records[::2], records[1::2]):
            self.assertEqual(a["seat"], b["seat"])
            self.assertEqual(a["entrants"], b["entrants"])
            self.assertEqual(a["final_stacks"], b["final_stacks"])
            self.assertEqual(sum(a["final_stacks"]), 6000)
            self.assertEqual(a["hero_rejected_actions"], 0)
        summary = summarize(records)
        self.assertEqual(summary["paired_mean_chip_gain"], 0)
        self.assertEqual(summary["paired_first_place_gain_pp"], 0)

    def test_candidate_rejection_is_visible(self):
        with patch.object(Baseline, "decide", return_value={"action": "raise", "amount": -1}):
            with self.assertRaisesRegex(ValueError, "Invalid action payload"):
                run_seed(77, engine_path=Path(os.environ["CSC4444_ENGINE"]) / "app" / "engine.py",
                         field="mixed", candidate="loose", control="loose", max_hands=1,
                         sources={}, only="candidate")
