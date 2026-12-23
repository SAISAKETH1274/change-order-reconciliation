import json
from pathlib import Path
import unittest

from change_order_tool.importer import import_records
from change_order_tool.matcher import reconcile


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class MatcherTests(unittest.TestCase):
    def setUp(self):
        self.records = import_records(
            EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv", EXAMPLES / "emails.csv"
        )

    def test_labeled_examples(self):
        results = {(row["job_id"], row["ticket_id"]): row for row in reconcile(self.records)}
        for case in json.loads((EXAMPLES / "labeled_cases.json").read_text()):
            with self.subTest(ticket=case["ticket_id"]):
                result = results[case["job_id"], case["ticket_id"]]
                self.assertEqual(result["flag"], case["expected_flag"])
                self.assertEqual([match["email_id"] for match in result["email_matches"]], case["matching_email_ids"])
                expected_order = case["matching_change_order_id"]
                self.assertEqual(
                    [match["change_order_id"] for match in result["change_request_matches"]],
                    [] if expected_order is None else [expected_order],
                )
        floor_move = results["E-2407", "TT-020"]
        self.assertEqual(floor_move["source"], {"file": "time_tickets.csv", "line": 4})
        self.assertEqual(floor_move["email_matches"][0]["source"], {"file": "emails.csv", "line": 2})

    def test_crew_report_can_flag_without_email(self):
        self.records["emails"] = []
        ticket = self.records["time_tickets"][-1]
        ticket["change_order_id"] = None
        decision = reconcile(self.records)[-1]
        self.assertTrue(decision["flag"])
        self.assertEqual(decision["reasons"], ["crew_reported_extra_work"])

    def test_matching_request_clears_flag(self):
        ticket = self.records["time_tickets"][2]
        order = self.records["change_orders"][0]
        order["title"] = "Relocate break room floor outlet"
        decision = reconcile(self.records)[2]
        self.assertFalse(decision["flag"])
        self.assertEqual(decision["change_request_matches"][0]["change_order_id"], order["change_order_id"])
        ticket["change_order_id"] = "CO-002"
        decision = reconcile(self.records)[2]
        self.assertFalse(decision["flag"])
        self.assertEqual(decision["change_request_matches"][0]["change_order_id"], "CO-002")

    def test_context_match_exposes_ambiguity_and_excludes_other_jobs(self):
        floor_move = self.records["time_tickets"][2]
        self.records["time_tickets"].extend([
            {**floor_move, "ticket_id": "TT-023"},
            {**floor_move, "job_id": "OTHER"},
            {**floor_move, "ticket_id": "TT-024", "work_date": "2026-11-10"},
        ])
        decisions = reconcile(self.records)
        for index in (2, 5):
            match, = decisions[index]["email_matches"]
            self.assertEqual(match["candidate_ticket_ids"], ["TT-020", "TT-023"])
        self.assertEqual(decisions[6]["email_matches"], [])
        self.assertEqual(decisions[7]["email_matches"], [])

        self.records["emails"][0]["body"] += "\nUse TT-023 for this work."
        decisions = reconcile(self.records)
        self.assertEqual(decisions[2]["email_matches"], [])
        self.assertEqual(decisions[5]["email_matches"][0]["basis"], "ticket_id")
