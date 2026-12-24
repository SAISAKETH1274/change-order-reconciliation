"""Score the matcher and review cards against the agreed labels for one synthetic job."""

from html import unescape
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from change_order_tool.importer import import_records
from change_order_tool.matcher import reconcile
from change_order_tool.review import _card, _suggested_requests


def _print_reference_scores(expected, actuals, cases):
    """Score each part of a cited change order separately. Labels that omit these fields skip this section."""
    flags = [ticket for ticket, label in expected.items() if label["flag"]]
    reviews = [ticket for ticket, label in expected.items() if label["needs_review"]]
    print("\nScored separately:")
    print(f"Flags raised: {sum(actuals[ticket]['flag'] for ticket in flags)} of {len(flags)}")
    print(f"Flags with the agreed reason: {sum(actuals[t]['reasons'] == expected[t]['reasons'] for t in flags)} of {len(flags)}")
    print(f"Routed to review: {sum(actuals[ticket]['needs_review'] for ticket in reviews)} of {len(reviews)}")
    for key, name in (("matching_change_order_ids", "Confirmed match"), ("partial_change_order_ids", "Partial match")):
        for ticket, label in expected.items():
            wanted, got = label.get(key, []), actuals[ticket][key]
            if wanted or got:
                print(f"{name} {ticket}: expected {wanted}, got {got} {'ok' if wanted == got else 'WRONG'}")
    for case in cases:
        wanted = case.get("expected_suggestion", {}).get("suggested_change_order_ids", [])
        for ticket in case["ticket_ids"]:
            got = actuals[ticket]["suggested_change_order_ids"]
            if wanted or got:
                print(f"Suggestion {ticket}: expected {wanted}, got {got} {'ok' if wanted == got else 'WRONG'}")


def main(job):
    records = import_records(job / "change_orders.csv", job / "time_tickets.csv", job / "emails.csv")
    cases = json.loads((job / "cases.json").read_text(encoding="utf-8"))
    expected = {ticket: label for case in cases for ticket, label in case["expected"].items()}
    tickets = {row["ticket_id"]: row for row in records["time_tickets"]}
    emails = {(row["job_id"], row["email_id"]): row for row in records["emails"]}
    decisions = {row["ticket_id"]: row for row in reconcile(records)}

    correct = 0
    missed, false_flags = [], []
    actuals = {}
    for ticket, label in expected.items():
        decision = decisions[ticket]
        actual = {
            "flag": decision["flag"],
            "needs_review": decision["needs_review"],
            "reasons": decision["reasons"],
            "matching_email_ids": [match["email_id"] for match in decision["email_matches"]],
            "matching_change_order_ids": [match["change_order_id"] for match in decision["change_request_matches"]],
            "cited_change_order_ids": [value for value in [tickets[ticket]["change_order_id"]] if value],
            # The matcher has no partial matches yet. This is the name a fix should use.
            "partial_change_order_ids": decision.get("partial_change_order_ids", []),
            "suggested_change_order_ids": [
                order["change_order_id"]
                for order in _suggested_requests(decision, tickets[ticket], records["change_orders"])
            ],
        }
        actuals[ticket] = actual
        differences = [f"{key}: expected {label[key]}, got {actual[key]}" for key in label if label[key] != actual[key]]
        correct += not differences
        if label["flag"] and not actual["flag"]:
            missed.append(ticket)
        if actual["flag"] and not label["flag"]:
            false_flags.append(ticket)
        print(f"{ticket} {'ok' if not differences else 'WRONG'}")
        for difference in differences:
            print(f"    {difference}")

    unresolved = [ticket for ticket in expected if decisions[ticket]["needs_review"]]
    print(f"\nTickets fully matching labels: {correct} of {len(expected)}")
    print(f"Extra work not flagged: {len(missed)} of {sum(row['flag'] for row in expected.values())} {missed}")
    print(f"Routine work flagged: {len(false_flags)} of {sum(not row['flag'] for row in expected.values())} {false_flags}")
    print(f"No evidence either way: {len(unresolved)} {unresolved}")
    if any("cited_change_order_ids" in label for label in expected.values()):
        queue = sum(row["flag"] or row["needs_review"] for row in actuals.values())
        wanted = sum(row["flag"] or row["needs_review"] for row in expected.values())
        print(f"Tickets in the queue: {queue}, expected {wanted}")
        _print_reference_scores(expected, actuals, cases)

    print("\nCard notes, scored separately:")
    for case in cases:
        if "expected_warning" not in case:
            continue
        for ticket in case["expected_warning"]["ticket_ids"]:
            card = unescape(_card(0, decisions[ticket], tickets[ticket], emails, None, "", records["change_orders"]))
            print(f"{ticket} {'shown' if case['expected_warning']['text'] in card else 'not shown'}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 evaluation/score.py evaluation/job_e2511")
    main(Path(sys.argv[1]))
