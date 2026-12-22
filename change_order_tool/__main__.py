"""Command-line interface for importing a change-order reconciliation snapshot."""

import argparse
from pathlib import Path

from .importer import ImportIssue, import_records, write_import


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", required=True, type=Path, help="Change-order log CSV")
    parser.add_argument("--tickets", required=True, type=Path, help="Time tickets CSV")
    parser.add_argument("--output", required=True, type=Path, help="Normalized JSON output")
    args = parser.parse_args()

    try:
        inputs = (args.log, args.tickets)
        if any(
            args.output.resolve() == path.resolve()
            or (args.output.exists() and path.exists() and args.output.samefile(path))
            for path in inputs
        ):
            raise ImportIssue("--output must be a different file from both input CSVs")

        records = import_records(args.log, args.tickets)
        write_import(records, args.output)
    except (ImportIssue, OSError) as error:
        parser.exit(1, f"Import failed: {error}\n")

    print(f"Imported {len(records['change_orders'])} change orders and "
          f"{len(records['time_tickets'])} time tickets into {args.output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
