from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from change_order_tool.importer import import_records
from change_order_tool.matcher import reconcile
from change_order_tool.review import _card, review_server


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ReviewTests(unittest.TestCase):
    def test_card_distinguishes_inactive_requests_from_missing_requests(self):
        records = import_records(EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv")
        ticket = records["time_tickets"][0]
        order = records["change_orders"][0]
        for status, reason in (
            ("rejected", "A matching change request was rejected."),
            ("void", "A matching change request is marked void."),
        ):
            with self.subTest(status=status):
                order["status"] = status
                decision = reconcile(records)[0]
                self.assertTrue(decision["flag"])
                card = _card(0, decision, ticket, {}, None, "test-token")
                self.assertIn(reason, card)
                self.assertIn("Matched change request · CO-001", card)
                self.assertIn(f"<p>{status.capitalize()}</p>", card)
                self.assertIn("change_orders.csv · line 2", card)
                self.assertNotIn("No matching change request found", card)

        ticket["change_order_id"] = "CO-009"
        decision = reconcile(records)[0]
        card = _card(0, decision, ticket, {}, None, "test-token")
        self.assertIn("No matching change request found", card)
        self.assertNotIn("Matched change request ·", card)

    def test_card_shows_unknown_reason_instead_of_failing(self):
        records = import_records(EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv")
        decision = {**reconcile(records)[0], "flag": True, "reasons": ["some_new_<reason>"]}
        card = _card(0, decision, records["time_tickets"][0], {}, None, "test-token")
        self.assertIn("<li>Some new &lt;reason&gt;</li>", card)

    def test_queue_lists_unresolved_tickets_after_flagged_ones(self):
        records = import_records(
            EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv", EXAMPLES / "emails.csv"
        )
        records["time_tickets"][0].update(description="Relocated lobby receptacle", change_order_id=None)
        records["reconciliation"] = reconcile(records)
        with TemporaryDirectory() as folder:
            with review_server(records, Path(folder) / "reviews.sqlite3", 0) as server:
                Thread(target=server.serve_forever, daemon=True).start()
                try:
                    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    connection.request("GET", "/")
                    response = connection.getresponse()
                    page = response.read().decode()
                    connection.close()
                finally:
                    server.shutdown()
        self.assertEqual(response.status, 200)
        self.assertIn("3 to review", page)
        positions = [page.index(text) for text in ("Ticket TT-020", "Ticket TT-022", "No evidence either way", "Ticket TT-018")]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("Ticket TT-021", page)
        self.assertEqual(page.count("Dismiss flag"), 2)
        self.assertEqual(page.count("Dismiss ticket"), 1)
