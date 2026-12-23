"""Score the matcher and review cards against the agreed labels for one synthetic job."""

from html import unescape
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from change_order_tool.importer import import_records
from change_order_tool.matcher import reconcile
from change_order_tool.review import _card


def main(job):
    records = import_records(job / "change_orders.csv", job / "time_tickets.csv", job / "emails.csv")
    cases = json.loads((job / "cases.json").read_text(encoding="utf-8"))
    expected = {ticket: label for case in cases for ticket, label in case["expected"].items()}
    tickets = {row["ticket_id"]: row for row in records["time_tickets"]}
    emails = {(row["job_id"], row["email_id"]): row for row in records["emails"]}
    decisions = {row["ticket_id"]: row for row in reconcile(records)}

    correct = 0
    missed, false_flags = [], []
    for ticket, label in expected.items():
        decision = decisions[ticket]
        actual = {
            "flag": decision["flag"],
            "needs_review": decision["needs_review"],
            "reasons": decision["reasons"],
            "matching_email_ids": [match["email_id"] for match in decision["email_matches"]],
            "matching_change_order_ids": [match["change_order_id"] for match in decision["change_request_matches"]],
        }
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
