from pathlib import Path
import unittest

from change_order_tool.importer import import_records
from change_order_tool.matcher import reconcile
from change_order_tool.review import _card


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
