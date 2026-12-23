"""Command-line interface for importing a change-order reconciliation snapshot."""

import argparse
from pathlib import Path

from .importer import ImportIssue, import_records, write_import
from .matcher import reconcile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", required=True, type=Path, help="Change-order log CSV")
    parser.add_argument("--tickets", required=True, type=Path, help="Time tickets CSV")
    parser.add_argument("--emails", type=Path, help="Selected emails CSV")
    parser.add_argument("--reconcile", action="store_true", help="Include reconciliation decisions in the output")
    parser.add_argument("--output", required=True, type=Path, help="Normalized JSON output")
    args = parser.parse_args()

    try:
        inputs = (args.log, args.tickets)
        if args.emails is not None:
            inputs += (args.emails,)
        if any(
            args.output.resolve() == path.resolve()
            or (args.output.exists() and path.exists() and args.output.samefile(path))
            for path in inputs
        ):
            raise ImportIssue("--output must be a different file from every input CSV")

        records = import_records(args.log, args.tickets, args.emails)
        if args.reconcile:
            records["reconciliation"] = reconcile(records)
        write_import(records, args.output)
    except (ImportIssue, OSError) as error:
        parser.exit(1, f"Import failed: {error}\n")

    order_count = f"{len(records['change_orders'])} change orders"
    ticket_count = f"{len(records['time_tickets'])} time tickets"
    counts = f"{order_count} and {ticket_count}"
    if "emails" in records:
        email_count = len(records["emails"])
        email_label = "email" if email_count == 1 else "emails"
        counts = f"{order_count}, {ticket_count}, and {email_count} {email_label}"
    print(f"Imported {counts} into {args.output}.")
    if args.reconcile:
        flagged = sum(decision["flag"] for decision in records["reconciliation"])
        print(f"Flagged {flagged} of {len(records['time_tickets'])} tickets for review.")
        unresolved = sum(decision["needs_review"] for decision in records["reconciliation"])
        if unresolved:
            verb = "ticket needs" if unresolved == 1 else "tickets need"
            print(f"{unresolved} more {verb} review: no matching change order or other evidence.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
