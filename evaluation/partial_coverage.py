"""Check the partial-coverage rule on fresh notes whose outcomes were written before the rule existed."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from change_order_tool.matcher import reconcile

rows = json.loads((Path(__file__).parent / "fresh_partial_notes.json").read_text(encoding="utf-8"))
totals = {"outcome": 0, "partial match": 0, "uncovered work": 0}
for row in rows:
    source = {"file": "fresh", "line": 1}
    decision, = reconcile({
        "change_orders": [{
            "job_id": "F", "change_order_id": "CO-1", "title": row["cited_title"], "status": "approved",
            "requested_amount": "1.00", "source": source,
        }],
        "time_tickets": [{
            "job_id": "F", "ticket_id": "TT-1", "work_date": "2026-12-01", "description": row["description"],
            "hours": "1.00", "change_order_id": "CO-1", "source": source,
        }],
    })
    outcome = "flag" if decision["flag"] else "review" if decision["needs_review"] else "clear"
    uncovered = decision.get("uncovered_work", [])
    named = row["expected_uncovered_work"]
    checks = {
        "outcome": outcome == row["expected_outcome"],
        "partial match": bool(decision.get("partial_change_requests")) == row["expected_partial_match"],
        "uncovered work": any(named in text for text in uncovered) if named else not uncovered,
    }
    for name, ok in checks.items():
        totals[name] += ok
    failed = ", ".join(name for name, ok in checks.items() if not ok)
    print(f"{'ok   ' if not failed else 'WRONG'} expected {row['expected_outcome']}, got {outcome}"
          f"{f' [{failed}]' if failed else ''}: {row['description']}")
print()
for name, count in totals.items():
    print(f"Correct {name}: {count} of {len(rows)}")
