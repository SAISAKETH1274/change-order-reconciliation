import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from change_order_tool.importer import ImportIssue, import_records


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.log = self.root / "orders.csv"
        self.tickets = self.root / "tickets.csv"
        self.emails = self.root / "emails.csv"
        self.log.write_bytes((EXAMPLES / "change_orders.csv").read_bytes())
        self.tickets.write_bytes((EXAMPLES / "time_tickets.csv").read_bytes())
        self.emails.write_bytes((EXAMPLES / "emails.csv").read_bytes())

    def test_example_preserves_decimal_values_source_and_unresolved_references(self):
        result = import_records(self.log, self.tickets)
        self.assertEqual(len(result["change_orders"]), 3)
        self.assertEqual(len(result["time_tickets"]), 5)
        self.assertEqual(result["change_orders"][0]["requested_amount"], "860.50")
        self.assertEqual(result["time_tickets"][0]["hours"], "4.50")
        self.assertEqual(result["time_tickets"][0]["source"], {"file": "tickets.csv", "line": 2})
        self.assertIsNone(result["time_tickets"][2]["change_order_id"])
        self.assertEqual(result["time_tickets"][4]["change_order_id"], "CO-009")
        self.assertNotIn("emails", result)

    def test_email_import_preserves_body_and_labels_reference_imported_records(self):
        output = self.root / "result.json"
        command = [
            sys.executable, "-m", "change_order_tool", "--log", str(self.log),
            "--tickets", str(self.tickets), "--emails", str(self.emails), "--output", str(output),
        ]
        run = subprocess.run(command, text=True, capture_output=True, check=True)
        self.assertIn("3 change orders, 5 time tickets, and 1 email", run.stdout)
        result = json.loads(output.read_text())
        email, = result["emails"]
        self.assertEqual(email["sent_date"], "2026-11-03")
        self.assertEqual(email["source"], {"file": "emails.csv", "line": 2})
        self.assertIn("furniture layout.\nThe issued electrical drawing", email["body"])

        floor_move, base_scope = json.loads((EXAMPLES / "labeled_cases.json").read_text())
        self.assertTrue(floor_move["expected_flag"])
        self.assertEqual(floor_move["matching_email_ids"], [email["email_id"]])
        self.assertEqual(floor_move["job_id"], email["job_id"])
        self.assertFalse(base_scope["expected_flag"])
        self.assertEqual(base_scope["matching_email_ids"], [])
        tickets = {(ticket["job_id"], ticket["ticket_id"]): ticket for ticket in result["time_tickets"]}
        for case in (floor_move, base_scope):
            ticket = tickets[case["job_id"], case["ticket_id"]]
            self.assertIsNone(case["matching_change_order_id"])
            self.assertIsNone(ticket["change_order_id"])

        rejected = subprocess.run(
            command[:-1] + [str(self.emails)], text=True, capture_output=True,
        )
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("--output must be a different file", rejected.stderr)
        self.assertEqual(self.emails.read_bytes(), (EXAMPLES / "emails.csv").read_bytes())

    def test_email_errors_report_source_line(self):
        original = self.emails.read_text()
        _, row = original.split("\n", 1)
        for contents, message in (
            (original.replace("2026-11-03", "2026-11-31"), r"emails\.csv:2: sent_date"),
            (original + row, r"emails\.csv:4: duplicate email_id"),
        ):
            with self.subTest(message=message):
                self.emails.write_text(contents)
                with self.assertRaisesRegex(ImportIssue, message):
                    import_records(self.log, self.tickets, self.emails)

    def test_multiline_quotes_preserve_starting_lines(self):
        self.tickets.write_text(
            "job_id,ticket_id,work_date,description,hours,change_order_id\n"
            'E-1,TT-1,2026-11-02,"Moved box,\nper revised drawing",4,\n'
            "E-1,TT-2,2026-11-03,Ran conduit,2.25,CO-002\n",
            encoding="utf-8-sig",
        )
        first, second = import_records(self.log, self.tickets)["time_tickets"]
        self.assertEqual(first["description"], "Moved box,\nper revised drawing")
        self.assertEqual((first["source"]["line"], second["source"]["line"]), (2, 4))

    def test_duplicate_ids_are_rejected_for_the_same_job(self):
        row = self.log.read_text().splitlines()[1]
        with self.log.open("a") as file:
            file.write(row + "\n")
        with self.assertRaisesRegex(ImportIssue, r"orders\.csv:5: duplicate change_order_id"):
            import_records(self.log, self.tickets)

    def test_rejects_invalid_dates_and_hours(self):
        original = self.tickets.read_text()
        for old, invalid, issue in (
            ("2026-11-02", "2026-11-31", "work_date must be a valid date"),
            (",4.5,", ",0,", "hours must be greater than zero"),
            (",4.5,", ",4.555,", "hours must be a nonnegative decimal"),
        ):
            with self.subTest(invalid=invalid):
                self.tickets.write_text(original.replace(old, invalid, 1))
                with self.assertRaisesRegex(ImportIssue, f"tickets\\.csv:2: {issue}"):
                    import_records(self.log, self.tickets)

    def test_failed_import_preserves_previous_snapshot(self):
        output = self.root / "result.json"
        command = [
            sys.executable, "-m", "change_order_tool", "--log", str(self.log),
            "--tickets", str(self.tickets), "--output", str(output),
        ]
        result = subprocess.run(command, text=True, capture_output=True, check=True)
        self.assertIn("Imported 3 change orders and 5 time tickets", result.stdout)
        previous = output.read_bytes()
        self.assertEqual(json.loads(previous)["schema_version"], 1)
        self.tickets.write_text("wrong,header\n")
        result = subprocess.run(command, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tickets.csv:1: expected CSV columns", result.stderr)
        self.assertEqual(output.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
