"""Check the cited-work rules on fresh pairs whose outcomes were written before each rule existed."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from change_order_tool.matcher import reconcile

DEFAULT = Path(__file__).parent / "job_e2512" / "fresh_conflicts.json"
rows = json.loads((Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT).read_text(encoding="utf-8"))
correct = 0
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
    key = "needs_review" if "expected_needs_review" in row else "flag"
    ok = decision["flag"] == row["expected_flag"] and decision[key] == row[f"expected_{key}"]
    correct += ok
    kind = f" ({row['conflicting']})" if row["conflicting"] else ""
    print(f"{'ok   ' if ok else 'WRONG'} expected {row[f'expected_{key}']}{kind}, got {decision[key]}: "
          f"{row['description']} | {row['cited_title']}")
print(f"\nCorrect: {correct} of {len(rows)}")
