"""Validate CSV exports and retain a source location for every imported record."""

import csv
import json
import re
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Optional


LOG_FIELDS = ("job_id", "change_order_id", "title", "status", "requested_amount")
TICKET_FIELDS = ("job_id", "ticket_id", "work_date", "description", "hours", "change_order_id")
EMAIL_FIELDS = ("job_id", "email_id", "sent_date", "sender", "subject", "body")
STATUSES = {"draft", "submitted", "approved", "rejected", "void"}
DECIMAL_PATTERN = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]{1,2}))?")


class ImportIssue(ValueError):
    """A source file cannot be imported as provided."""


def _decimal(value, field):
    match = DECIMAL_PATTERN.fullmatch(value)
    if not match:
        raise ValueError(f"{field} must be a nonnegative decimal with up to two fractional digits")
    return f"{match[1]}.{(match[2] or '').ljust(2, '0')}"


def _change_order(row):
    status = row["status"].lower()
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(sorted(STATUSES))}")
    return {**row, "status": status, "requested_amount": _decimal(row["requested_amount"], "requested_amount")}


def _validate_date(row, field):
    try:
        parsed = date.fromisoformat(row[field])
    except ValueError as error:
        raise ValueError(f"{field} must be a valid date in YYYY-MM-DD format") from error
    if parsed.isoformat() != row[field]:
        raise ValueError(f"{field} must be in YYYY-MM-DD format")


def _time_ticket(row):
    _validate_date(row, "work_date")
    hours = _decimal(row["hours"], "hours")
    if hours == "0.00":
        raise ValueError("hours must be greater than zero")
    return {**row, "hours": hours, "change_order_id": row["change_order_id"] or None}


def _email(row):
    _validate_date(row, "sent_date")
    return row


def _read_csv(path, fields, id_field, normalize, optional_fields=()):
    records = []
    identities = set()
    line = 1
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, strict=True)
            names = [value.strip() for value in next(reader, [])]
            if len(names) != len(fields) or set(names) != set(fields):
                raise ImportIssue(f"{path}:1: expected CSV columns {', '.join(fields)}")

            while True:
                line = reader.line_num + 1
                values = next(reader, None)
                if values is None:
                    break
                if not values:
                    continue
                if len(values) != len(names):
                    raise ImportIssue(f"{path}:{line}: expected {len(names)} fields, got {len(values)}")

                row = dict(zip(names, (value.strip() for value in values)))
                missing = [field for field in fields if not row[field] and field not in optional_fields]
                if missing:
                    raise ImportIssue(f"{path}:{line}: missing value for {', '.join(missing)}")

                identity = (row["job_id"], row[id_field])
                if identity in identities:
                    raise ImportIssue(f"{path}:{line}: duplicate {id_field} {row[id_field]!r} for job {row['job_id']!r}")
                try:
                    record = normalize(row)
                except ValueError as error:
                    raise ImportIssue(f"{path}:{line}: {error}") from error

                identities.add(identity)
                records.append({**record, "source": {"file": path.name, "line": line}})
    except (OSError, UnicodeError, csv.Error) as error:
        raise ImportIssue(f"{path}:{line}: {error}") from error
    return records


def import_records(log_path: Path, tickets_path: Path, emails_path: Optional[Path] = None) -> dict:
    """Read project records without inferring matches or changing the inputs."""
    records = {
        "schema_version": 1,
        "change_orders": _read_csv(log_path, LOG_FIELDS, "change_order_id", _change_order),
        "time_tickets": _read_csv(
            tickets_path, TICKET_FIELDS, "ticket_id", _time_ticket, optional_fields=("change_order_id",)
        ),
    }
    if emails_path is not None:
        records["emails"] = _read_csv(emails_path, EMAIL_FIELDS, "email_id", _email)
    return records


def write_import(records: dict, output: Path) -> None:
    """Publish a complete snapshot, replacing an earlier snapshot only after the write succeeds."""
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as file:
            temp_path = Path(file.name)
            json.dump(records, file, indent=2, ensure_ascii=False)
            file.write("\n")
        temp_path.replace(output)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
