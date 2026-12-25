import json
from pathlib import Path
import unittest

from change_order_tool.importer import import_records
from change_order_tool.matcher import WORK_KINDS, _named, reconcile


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

    def test_rejected_or_void_request_does_not_clear_flag(self):
        ticket = self.records["time_tickets"][2]
        order = self.records["change_orders"][0]
        order["title"] = "Relocate break room floor outlet"
        for reference in (None, order["change_order_id"]):
            for status in ("draft", "submitted", "approved", "rejected", "void"):
                with self.subTest(reference=reference, status=status):
                    ticket["change_order_id"] = reference
                    order["status"] = status
                    decision = reconcile(self.records)[2]
                    inactive = status in ("rejected", "void")
                    self.assertEqual(decision["flag"], inactive)
                    self.assertEqual(
                        decision["reasons"],
                        [f"change_request_{status}", "email_requests_matching_work"] if inactive else [],
                    )
                    match, = decision["change_request_matches"]
                    self.assertEqual(match["status"], status)

    def test_inactive_request_flags_without_other_evidence(self):
        self.records["emails"] = []
        self.records["change_orders"][0]["status"] = "void"
        decision = reconcile(self.records)[0]
        self.assertEqual(decision["reasons"], ["change_request_void"])

    def test_active_request_clears_flag_despite_rejected_duplicate(self):
        rejected, active = self.records["change_orders"][:2]
        rejected.update(title="Relocate break room floor outlet", status="rejected")
        active.update(title="Move break room floor box", status="submitted")
        decision = reconcile(self.records)[2]
        self.assertFalse(decision["flag"])
        self.assertEqual([match["status"] for match in decision["change_request_matches"]], ["rejected", "submitted"])

    def test_needs_review_marks_only_tickets_without_evidence(self):
        self.assertEqual([row["needs_review"] for row in reconcile(self.records)], [False] * 5)
        ticket = self.records["time_tickets"][3]
        for description, expected in (
            ("Installed south corridor fixtures", True),
            ("Relocated lobby receptacle", True),
            ("Installed fixtures, not per base scope", True),
            ("Installed fixtures per the base scope", False),
            ("Installed fixtures as extra work", False),
        ):
            with self.subTest(description=description):
                ticket["description"] = description
                decision = reconcile(self.records)[3]
                self.assertEqual(decision["needs_review"], expected)
                self.assertEqual(decision["flag"], "extra work" in description)

    def test_crew_note_needs_external_request_and_work_change(self):
        ticket = self.records["time_tickets"][3]
        for description, expected in (
            ("Ran new circuit for owner's copier. GC super asked for it on site", True),
            ("Added a dedicated circuit at the superintendent\u2019s direction", True),
            ("GC asked when rough-in would be done", False),
            ("GC asked for cleanup", False),
            ("Added two outlets in office", False),
            ("Added two outlets in office. GC asked when rough-in would be done", False),
            ("Installed new fixtures per base scope, GC asked for them early", False),
        ):
            with self.subTest(description=description):
                ticket["description"] = description
                decision = reconcile(self.records)[3]
                self.assertEqual(decision["flag"], expected)
                self.assertEqual(decision["reasons"], ["crew_reported_extra_work"] if expected else [])

    def test_cited_request_conflict_needs_different_work_and_place(self):
        ticket = self.records["time_tickets"][3]
        order = self.records["change_orders"][0]
        ticket["change_order_id"] = order["change_order_id"]
        lights = "Replace lobby light fixtures"
        readers = "Install additional conduit for east entrance access control"
        for description, title, conflict in (
            ("Installed two dedicated circuits in server room", lights, True),
            ("Ran conduit for east entrance card readers", lights, True),
            ("Ran pipe to the badge readers at east door", readers, False),
            ("Ran conduit in server room", lights, False),
            ("Installed two dedicated circuits", lights, False),
            ("Replaced lights in server room", lights, False),
            ("Added outlet in lobby", lights, False),
            ("Ran feed from electrical room panel for new cans", lights, False),
            ("Ran circuit from electrical room to server room", lights, True),
            ("Removed outlets from break room", lights, True),
            ("Fed new pendants out of the server room panel", lights, False),
            ("Homerun back to electrical room panel for new sconces", lights, False),
            ("Removed breakers from electrical room panel", lights, True),
            ("Homerun from server room panel to break room receptacles", lights, True),
        ):
            with self.subTest(description=description):
                ticket["description"] = description
                order["title"] = title
                decision = reconcile(self.records)[3]
                self.assertEqual(decision["flag"], conflict)
                self.assertFalse(decision["needs_review"])
                expected = ["cited_change_request_covers_different_work"] if conflict else []
                self.assertEqual(decision["reasons"], expected)
                matched, conflicting = decision["change_request_matches"], decision["conflicting_change_requests"]
                listed, other = (conflicting, matched) if conflict else (matched, conflicting)
                self.assertEqual([row["change_order_id"] for row in listed], ["CO-001"])
                self.assertEqual(other, [])

    def test_cited_request_needs_review_when_note_names_no_work(self):
        ticket = self.records["time_tickets"][3]
        order = self.records["change_orders"][0]
        ticket["change_order_id"] = order["change_order_id"]
        for description, status, vague in (
            ("Continued work from yesterday", "approved", True),
            ("Worked on CO-001 on second floor", "submitted", True),
            ("Continued pulling MC", "approved", False),
            ("Finished per base scope", "approved", False),
            ("Extra work", "approved", False),
        ):
            with self.subTest(description=description):
                ticket["description"] = description
                order["status"] = status
                decision = reconcile(self.records)[3]
                self.assertFalse(decision["flag"])
                self.assertEqual(decision["needs_review"], vague)
                self.assertEqual(len(decision["unverified_change_requests"]), int(vague))
                self.assertEqual(len(decision["change_request_matches"]), int(not vague))
        ticket["description"] = "Continued work from yesterday"
        order["status"] = "rejected"
        decision = reconcile(self.records)[3]
        self.assertEqual(decision["reasons"], ["change_request_rejected"])
        self.assertFalse(decision["needs_review"])

    def test_work_beyond_the_cited_request_is_a_partial_match(self):
        ticket = self.records["time_tickets"][3]
        order = self.records["change_orders"][0]
        ticket["change_order_id"] = order["change_order_id"]
        order["title"] = "Replace lobby light fixtures"
        for description, flag, review, uncovered in (
            ("Swapped lobby lights and added a receptacle at reception", True, False, ["added a receptacle at reception"]),
            ("Swapped lobby lights, patched the fixture openings, and hauled off the old fixtures", False, False, []),
            ("Swapped lobby lights and did some extra work", False, True, []),
            ("Swapped lobby lights, extra work per CO-001", False, False, []),
            ("Swapped lobby lights, added a circuit for them", False, False, []),
            ("Hung cans in the lobby and ran a circuit to the cans", False, False, []),
            ("Hung cans in the lobby and added an outlet to power the new cans", False, False, []),
            ("Hung cans in the lobby and added an outlet by the window", True, False, ["added an outlet by the window"]),
        ):
            with self.subTest(description=description):
                ticket["description"] = description
                decision = reconcile(self.records)[3]
                self.assertEqual((decision["flag"], decision["needs_review"]), (flag, review))
                self.assertEqual(decision["uncovered_work"], uncovered)
                self.assertEqual(
                    decision["reasons"], ["work_not_covered_by_cited_change_request"] if flag else []
                )
                partial = flag or review
                self.assertEqual(len(decision["partial_change_requests"]), int(partial))
                self.assertEqual(len(decision["change_request_matches"]), int(not partial))

    def test_shorthand_needs_supporting_words(self):
        for note, kinds in (
            ("hung cans in the lobby", {"lighting"}),
            ("trimmed out two new cans", {"lighting"}),
            ("moved trash cans out of the way", set()),
            ("replaced trash cans", set()),
            ("installed cans of paint", set()),
            ("swapped out cans for trash pickup", set()),
            ("cleared out the cans", set()),
            ("mounted readers at the server room door", {"access control"}),
            ("ran pipe to readers at the east door", {"access control"}),
            ("let the meter readers at the east door in", set()),
            ("waited on the readers", set()),
        ):
            with self.subTest(note=note):
                self.assertEqual(_named(WORK_KINDS, note), kinds)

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
