"""Identify tickets that may need a change request."""

import re
from datetime import date


EMAIL_WINDOW_DAYS = 3
INACTIVE_STATUSES = ("rejected", "void")
LOCATION = re.compile(r"\b(?:break room|reception desk|(?:north|south) corridor)\b")
ITEM = re.compile(r"\b(?:floor (?:box|outlet)s?|outlets?|conduit|fixtures?)\b")
MOVE = re.compile(r"\b(?:move|moved|relocate|relocated)\b")
REQUEST = re.compile(r"\b(?:please|requested|at (?:the )?owner(?:'s)? request)\b")
EXTRA = re.compile(r"\b(?:extra work|out[- ]of[- ]scope|at (?:the )?owner(?:'s)? request)\b")

BASE_SCOPE = re.compile(r"(?<!not )\bper (?:the )?base scope\b")

PARTY = r"(?:owner|gc|general contractor|superintendent|super|customer|client|tenant|architect)"
# Questions, scheduling, and cleanup requests do not ask for a change to the work.
ROUTINE_ASK = (
    r"(?:when|if|whether|about|how|why|what|where"
    r"|(?:(?:us|crew) )?(?:for|to) (?:(?:a|an|the|some) )?(?:clean|schedule|status|update|finish|hurry))"
)
EXTERNAL_REQUEST = re.compile(
    rf"\b{PARTY}(?:'s)?(?: (?:super|superintendent|rep))? (?:asked|requested|directed|instructed)\b(?! {ROUTINE_ASK})"
    rf"|(?<!not )\b(?:requested|directed) by (?:the )?{PARTY}\b"
    rf"|\b(?:at|per) (?:the )?{PARTY}(?:'s)? (?:request|direction|instruction)s?\b"
)
WORK_CHANGE = re.compile(
    r"\b(?:added|moved|relocated|rerouted|upsized"
    r"|(?:ran|installed|mounted|pulled|wired) (?:(?:a|an|the|one|two) )?(?:new|additional|extra|dedicated|temporary))\b"
)


def _crew_reports_extra_work(description):
    text = " ".join(description.lower().replace("\u2019", "'").split())
    if EXTRA.search(text):
        return True
    # A request alone may be about timing, and a change alone may be planned, so require both.
    return bool(EXTERNAL_REQUEST.search(text) and WORK_CHANGE.search(text) and not BASE_SCOPE.search(text))


def _work_details(text):
    text = text.lower()
    location = LOCATION.search(text)
    item = ITEM.search(text)
    if location is None or item is None or MOVE.search(text) is None:
        return None
    equipment = item.group().rstrip("s")
    if equipment == "floor box":
        equipment = "floor outlet"
    return location.group(), equipment, "move"


def reconcile(records):
    """Return a decision and source-linked evidence for every imported ticket."""
    tickets = records["time_tickets"]
    orders = records["change_orders"]
    ticket_details = [_work_details(ticket["description"]) for ticket in tickets]
    email_matches = [[] for _ in tickets]

    for email in records.get("emails", []):
        text = f"{email['subject']}\n{email['body']}".lower()
        if not REQUEST.search(text):
            continue
        same_job = [index for index, ticket in enumerate(tickets) if ticket["job_id"] == email["job_id"]]
        explicit = [
            index for index in same_job
            if re.search(rf"(?<![\w-]){re.escape(tickets[index]['ticket_id'].lower())}(?![\w-])", text)
        ]
        candidates = explicit
        basis = "ticket_id"
        if not explicit:
            details = _work_details(text)
            if details is None:
                continue
            sent = date.fromisoformat(email["sent_date"])
            candidates = [
                index for index in same_job
                if ticket_details[index] == details
                and 0 <= (date.fromisoformat(tickets[index]["work_date"]) - sent).days <= EMAIL_WINDOW_DAYS
            ]
            basis = "job_date_location_and_work"

        for index in candidates:
            email_matches[index].append({
                "email_id": email["email_id"],
                "source": email["source"],
                "basis": basis,
                "candidate_ticket_ids": [tickets[candidate]["ticket_id"] for candidate in candidates],
            })

    decisions = []
    for ticket, details, emails in zip(tickets, ticket_details, email_matches):
        same_job = [order for order in orders if order["job_id"] == ticket["job_id"]]
        reference = ticket["change_order_id"]
        if reference is not None:
            matches = [order for order in same_job if order["change_order_id"] == reference]
        else:
            matches = [
                order for order in same_job
                if details is not None and _work_details(order["title"]) == details
            ]

        reasons = []
        if reference is not None and not matches:
            reasons.append("referenced_change_request_missing")
        # A rejected or void request does not cover the work, but any other match does.
        statuses = {order["status"] for order in matches}
        if statuses.issubset(INACTIVE_STATUSES):
            reasons.extend(f"change_request_{status}" for status in INACTIVE_STATUSES if status in statuses)
            if _crew_reports_extra_work(ticket["description"]):
                reasons.append("crew_reported_extra_work")
            if emails:
                reasons.append("email_requests_matching_work")
        decisions.append({
            "job_id": ticket["job_id"],
            "ticket_id": ticket["ticket_id"],
            "source": ticket["source"],
            "flag": bool(reasons),
            "reasons": reasons,
            # Nothing was found either way, which differs from a ticket the rules could clear.
            "needs_review": not reasons and not matches and not BASE_SCOPE.search(ticket["description"].lower()),
            "email_matches": emails,
            "change_request_matches": [
                {
                    "change_order_id": order["change_order_id"],
                    "status": order["status"],
                    "source": order["source"],
                }
                for order in matches
            ],
        })
    return decisions
