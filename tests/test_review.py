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
        positions = [page.index(text) for text in ("Ticket TT-020", "Ticket TT-022", "Not enough information to decide", "Ticket TT-018")]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("Ticket TT-021", page)
        self.assertEqual(page.count("Dismiss flag"), 2)
        self.assertEqual(page.count("Dismiss ticket"), 1)

    def test_shared_email_note_names_every_ticket(self):
        records = import_records(
            EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv", EXAMPLES / "emails.csv"
        )
        emails = {(row["job_id"], row["email_id"]): row for row in records["emails"]}
        first = records["time_tickets"][2]
        card = _card(0, reconcile(records)[2], first, emails, None, "test-token")
        self.assertNotIn("may apply to", card)
        for extra, listed in (("TT-023", "both TT-020 and TT-023"), ("TT-024", "TT-020, TT-023, and TT-024")):
            records["time_tickets"].append({**first, "ticket_id": extra})
            for index in (2, -1):
                with self.subTest(extra=extra, index=index):
                    ticket = records["time_tickets"][index]
                    card = _card(0, reconcile(records)[index], ticket, emails, None, "test-token")
                    self.assertIn(f"EM-001 may apply to {listed}. Check whether", card)
                    self.assertIn("for the same outlet move or overlap", card)
                    self.assertNotIn("Check which one matches", card)

    def test_possible_replacement_is_separate_from_the_cited_request(self):
        records = import_records(EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv")
        cited, other = records["change_orders"][:2]
        cited["status"] = "rejected"
        ticket = records["time_tickets"][0]
        title = "Relocate reception desk outlets - revised"
        for changes, shown in (
            ({"title": title, "status": "submitted"}, "at a revised price and is still pending"),
            ({"title": title, "status": "approved"}, "at a revised price and is approved"),
            ({"title": title, "status": "submitted", "requested_amount": "860.50"}, "same work and is still pending"),
            ({"title": title, "status": "void"}, None),
            ({"title": title, "status": "submitted", "job_id": "OTHER"}, None),
            ({"title": "Relocate reception desk", "status": "submitted"}, None),
        ):
            with self.subTest(changes=changes):
                orders = [cited, {**other, **changes}]
                decision = reconcile({**records, "change_orders": orders})[0]
                self.assertEqual(decision["reasons"], ["change_request_rejected"])
                card = _card(0, decision, ticket, {}, None, "test-token", orders)
                self.assertIn("Matched change request · CO-001", card)
                if shown is None:
                    self.assertNotIn("Possible replacement", card)
                else:
                    self.assertIn("Possible replacement · CO-002", card)
                    self.assertIn(shown, card)
                    self.assertIn("change_orders.csv · line 3", card)

    def test_conflicting_request_is_shown_and_not_called_missing(self):
        records = import_records(EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv")
        order, ticket = records["change_orders"][0], records["time_tickets"][0]
        order["title"] = "Replace lobby light fixtures"
        ticket["description"] = "Installed two dedicated circuits in server room"
        for status, state in (("approved", "is approved"), ("submitted", "is still pending"), ("draft", "is still a draft")):
            with self.subTest(status=status):
                order["status"] = status
                card = _card(0, reconcile(records)[0], ticket, {}, None, "test-token", records["change_orders"])
                self.assertIn("is in the log but appears to cover different work", card)
                self.assertIn("Cited change request · CO-001", card)
                self.assertIn("<strong>Replace lobby light fixtures</strong>", card)
                self.assertIn(f"<p>{status.capitalize()}</p>", card)
                self.assertIn(f"TT-018 cites CO-001, which {state} for “Replace lobby light fixtures”.", card)
                self.assertIn("change_orders.csv · line 2", card)
                self.assertNotIn("No matching change request found", card)

    def test_possible_match_needs_the_same_work_and_place(self):
        records = import_records(EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv")
        cited, other = records["change_orders"][:2]
        cited["title"] = "Replace lobby light fixtures"
        ticket = records["time_tickets"][0]
        ticket["description"] = "Ran conduit for east entrance card readers"
        fits = "Install additional conduit for east entrance access control"
        for changes, shown in (
            ({"title": fits, "status": "approved"}, True),
            ({"title": fits, "status": "void"}, False),
            ({"title": fits, "status": "approved", "job_id": "OTHER"}, False),
            ({"title": "Install access control in server room", "status": "approved"}, False),
            ({"title": "Add outlets at east entrance", "status": "approved"}, False),
        ):
            with self.subTest(changes=changes):
                orders = [cited, {**other, **changes}]
                decision = reconcile({**records, "change_orders": orders})[0]
                self.assertEqual(decision["reasons"], ["cited_change_request_covers_different_work"])
                self.assertEqual(decision["change_request_matches"], [])
                card = _card(0, decision, ticket, {}, None, "test-token", orders)
                self.assertIn("Cited change request · CO-001", card)
                if shown:
                    self.assertIn("Possible match · CO-002", card)
                    self.assertIn("change_orders.csv · line 3", card)
                    self.assertIn("Check which number is correct before billing", card)
                else:
                    self.assertNotIn("Possible match", card)
                    self.assertIn("Check the change-order number before billing", card)

    def test_vague_cited_ticket_shows_the_request_to_verify(self):
        records = import_records(EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv")
        ticket = records["time_tickets"][0]
        ticket["description"] = "Continued work from yesterday"
        for hours, which in (("8.00", "these 8 hours belong"), ("4.50", "these 4.5 hours belong"),
                             ("10.00", "these 10 hours belong"), ("1.00", "this 1 hour belongs")):
            with self.subTest(hours=hours):
                ticket["hours"] = hours
                card = _card(0, reconcile(records)[0], ticket, {}, None, "test-token", records["change_orders"])
                self.assertIn("Cited change request · CO-001", card)
                self.assertIn("Relocate reception desk outlets", card)
                self.assertIn("TT-018 cites CO-001, which is approved, but the ticket does not describe the work.", card)
                self.assertIn(f"Check that {which} to CO-001 before billing.", card)
                self.assertIn("change_orders.csv · line 2", card)
                self.assertNotIn("no matching change request", card.lower())

    def test_partial_match_asks_about_the_uncovered_work_and_its_hours(self):
        records = import_records(EXAMPLES / "change_orders.csv", EXAMPLES / "time_tickets.csv")
        records["change_orders"][0]["title"] = "Replace lobby light fixtures"
        ticket = records["time_tickets"][0]
        for description, hours, expected in (
            ("Swapped lobby lights, also added outlet at reception", "7.00",
             "an added outlet that CO-001 does not mention. Check whether the outlet was approved, "
             "and how many of the 7 hours belong to it, before billing."),
            ("Swapped lobby lights and moved two outlets", "1.00",
             "moved outlets that CO-001 does not mention. Check whether the outlets were approved, "
             "and how much of the 1 hour belongs to them, before billing."),
            ("Swapped lobby lights, added a receptacle, and mounted cameras", "7.00",
             "an added receptacle and added cameras that CO-001 does not mention. Check whether that work was approved, "
             "and how many of the 7 hours belong to it, before billing."),
            ("Swapped lobby lights and ran a new feed from the existing panel", "7.00",
             "The ticket also describes running a new feed. Check whether that work was covered by CO-001, "
             "and how many of the 7 hours belong to it, before billing."),
            ("Swapped lobby lights and installed a new panel to serve the lobby fixtures", "7.00",
             "The ticket also describes installing a new panel. Check whether that work was covered by CO-001, "
             "and how many of the 7 hours belong to it, before billing."),
            ("Swapped lobby lights and did some extra work", "7.00",
             "also mentions other work without describing it. Ask what it was, "
             "and how many of the 7 hours belong to it, before billing."),
        ):
            with self.subTest(description=description):
                ticket.update(description=description, hours=hours)
                card = _card(0, reconcile(records)[0], ticket, {}, None, "test-token", records["change_orders"])
                self.assertIn("Partial match · CO-001", card)
                self.assertIn("change_orders.csv · line 2", card)
                self.assertIn(expected, card)
                self.assertNotIn("no matching change request", card.lower())
