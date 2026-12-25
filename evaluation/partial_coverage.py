"""Check the partial-coverage rule on fresh notes whose outcomes were written before the rule existed."""

from html import unescape
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from change_order_tool.matcher import reconcile
from change_order_tool.review import _card

DEFAULT = Path(__file__).parent / "fresh_partial_notes.json"
rows = json.loads((Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT).read_text(encoding="utf-8"))
totals = {"outcome": 0, "partial match": 0, "uncovered work": 0}
if any("expected_card" in row for row in rows):
    totals["card wording"] = 0
for row in rows:
    source = {"file": "fresh", "line": 1}
    records = {
        "change_orders": [{
            "job_id": "F", "change_order_id": "CO-1", "title": row["cited_title"], "status": "approved",
            "requested_amount": "1.00", "source": source,
        }],
        "time_tickets": [{
            "job_id": "F", "ticket_id": "TT-1", "work_date": "2026-12-01", "description": row["description"],
            "hours": row.get("hours", "1.00"), "change_order_id": "CO-1", "source": source,
        }],
    }
    decision, = reconcile(records)
    outcome = "flag" if decision["flag"] else "review" if decision["needs_review"] else "clear"
    uncovered = decision.get("uncovered_work", [])
    named = row["expected_uncovered_work"]
    checks = {
        "outcome": outcome == row["expected_outcome"],
        "partial match": bool(decision.get("partial_change_requests")) == row["expected_partial_match"],
        "uncovered work": any(named in text for text in uncovered) if named else not uncovered,
    }
    if "card wording" in totals:
        card = unescape(_card(0, decision, records["time_tickets"][0], {}, None, "", records["change_orders"]))
        checks["card wording"] = row["expected_card"] is None or row["expected_card"] in card
    for name, ok in checks.items():
        totals[name] += ok
    failed = ", ".join(name for name, ok in checks.items() if not ok)
    print(f"{'ok   ' if not failed else 'WRONG'} expected {row['expected_outcome']}, got {outcome}"
          f"{f' [{failed}]' if failed else ''}: {row['description']}")
print()
for name, count in totals.items():
    print(f"Correct {name}: {count} of {len(rows)}")
