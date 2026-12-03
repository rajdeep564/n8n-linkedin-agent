"""Run: python -m unittest deck.test_rules  (from the agent folder)

The Payment Journal fixture must pass. Each mutation recreates a mistake a real draft made
and must be caught by the matching rule.
"""
import copy
import json
import unittest
from pathlib import Path

from deck.rules import critique

ROOT = Path(__file__).resolve().parent / "fixtures" / "payment-journal"
SPEC = json.loads((ROOT / "spec.json").read_text(encoding="utf-8"))


def checks(spec, history=()):
    return {f["check"] for f in critique(spec, history, ROOT)}


def slide(spec, layout):
    return next(s for s in spec["slides"] if s["layout"] == layout)


class FixtureRules(unittest.TestCase):
    def setUp(self):
        self.spec = copy.deepcopy(SPEC)

    def test_fixture_passes(self):
        self.assertEqual(critique(self.spec, [], ROOT), [])

    def test_failure_drawn_as_success(self):
        self.spec["slides"][0]["flow"]["status"] = "success"
        self.assertIn("failure-colour", checks(self.spec))

    def test_model_picks_colours(self):
        self.spec["slides"][1]["color"] = "#3F6B25"
        self.assertIn("no-colours", checks(self.spec))

    def test_sequence_stops_halfway(self):
        slide(self.spec, "sequence")["messages"].pop()
        self.assertIn("sequence-closes", checks(self.spec))

    def test_code_starts_mid_statement(self):
        code = slide(self.spec, "code")
        code["code"] = code["code"][5:]
        self.assertIn("code-statement", checks(self.spec))

    def test_wrong_line_highlighted(self):
        slide(self.spec, "code")["key_line"] = "NOT IN THE SNIPPET"
        self.assertIn("code-key-line", checks(self.spec))

    def test_paraphrased_code(self):
        slide(self.spec, "code")["code"][6] = "DO UPDATE"
        self.assertIn("code-source", checks(self.spec))

    def test_invented_code_without_source(self):
        code = slide(self.spec, "code")
        code.pop("source")
        code["code"] = ["if (!target) {", "  throw new Error('bad');", "}"]
        code["key_line"] = "throw"
        self.assertIn("code-source", checks(self.spec))

    def test_risk_not_shown_as_warning(self):
        slide(self.spec, "decision").pop("takeaway_status")
        self.assertIn("warning-style", checks(self.spec))

    def test_question_repeated_on_last_slide(self):
        self.spec["slides"][-1]["closing"] = ["Which constraint", "protects your balance?"]
        self.assertIn("closing-statement", checks(self.spec))

    def test_hook_does_not_match_cover(self):
        self.spec["caption"] = "The database credited $25. Then the HTTP connection dropped.\n" + self.spec["caption"].split("\n", 1)[1]
        self.assertIn("hook-matches-cover", checks(self.spec))

    def test_ambiguous_count(self):
        self.spec["caption"] = self.spec["caption"].replace("The ledger row, balance update and outbox row commit", "All three writes commit")
        self.assertIn("name-the-items", checks(self.spec))

    def test_missing_my_take(self):
        self.spec["caption"] = self.spec["caption"].replace("[MY TAKE]", "")
        self.assertIn("my-take", checks(self.spec))

    def test_stock_question_and_generic_tags(self):
        self.spec["caption"] += "\nWhich detail would you check first?\n#SoftwareEngineering #FullStack"
        found = checks(self.spec)
        self.assertTrue({"stock-line", "hashtags", "cta"} <= found)

    def test_stale_evidence(self):
        self.spec["spec_updated"] = "2026-12-04T09:00:00"
        self.assertIn("stale-evidence", checks(self.spec))

    def test_one_layout_everywhere(self):
        for s in self.spec["slides"][1:]:
            s["layout"] = "rows"
            s["rows"] = [["A", "b"], ["C", "d"]]
        found = checks(self.spec)
        self.assertTrue({"layout-variety", "diagram-variety"} <= found)

    def test_uncited_slide(self):
        self.spec["slides"][2]["evidence"] = ["S99"]
        self.assertIn("evidence", checks(self.spec))

    def test_repeat_of_recent_post(self):
        history = [{"id": "older", "week": "2026-11-23", "caption": self.spec["caption"],
                    "layouts": [s["layout"] for s in self.spec["slides"]]}]
        found = checks(dict(self.spec, id="new-deck"), history)
        self.assertTrue({"repeat-layout", "repeat-caption"} <= found)

    def test_heading_too_long(self):
        self.spec["slides"][4]["heading"] = ["Only the winning transaction"]
        self.assertIn("text-budget", checks(self.spec))


if __name__ == "__main__":
    unittest.main()
