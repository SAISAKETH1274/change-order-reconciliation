"""Serve a local review queue for a reconciliation report."""

import argparse
from contextlib import closing
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from pathlib import Path
from secrets import token_urlsafe
import sqlite3
from urllib.parse import parse_qs

from .matcher import FEED, INACTIVE_STATUSES, WORK_KINDS, _added_item, _named, _places, _work_details


STATUSES = {"confirmed": "Confirmed for follow-up", "dismissed": "Dismissed"}
REASONS = {
    "referenced_change_request_missing": "The change request referenced on the ticket is missing from the log.",
    "change_request_rejected": "A matching change request was rejected.",
    "change_request_void": "A matching change request is marked void.",
    "cited_change_request_covers_different_work":
        "The cited change request is in the log but appears to cover different work.",
    "work_not_covered_by_cited_change_request": "The cited change request appears to cover only part of this work.",
    "crew_reported_extra_work": "The crew reported possible extra work.",
    "email_requests_matching_work": "An email requests work that likely matches this ticket.",
}
NO_EVIDENCE = "The rules found no matching change request and no other evidence. Check whether this was extra work."
UNVERIFIED = "The ticket cites a change request but does not describe the work."
UNNAMED = "The ticket mentions work beyond the cited change request but does not describe it."
MATCH_BASES = {
    "ticket_id": "The email references this ticket ID.",
    "job_date_location_and_work": "Job, timing, location, and work description line up.",
}

STYLE = """
    * { box-sizing: border-box; }
    body { margin: 0; font: 16px/1.55 system-ui, sans-serif; color: #192b28; background: #f4f6f2; }
    main { max-width: 1000px; margin: auto; padding: 48px 20px; }
    h1, h2, h3, p { margin: 0; }
    h1 { font-size: clamp(2rem, 5vw, 3rem); letter-spacing: -.05em; }
    h2 { font-size: 1.35rem; line-height: 1.3; }
    .group { margin-top: 40px; }
    h3 { font-size: .95rem; margin-bottom: 6px; }
    .summary, .meta { color: #4c625c; }
    .card { background: white; border: 1px solid #d5ded7; border-radius: 12px; margin-top: 20px; padding: 24px; }
    .card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
    .status { background: #f5eed8; border-radius: 20px; padding: 4px 12px; font-size: .875rem; }
    .resolved { background: #e6efe9; }
    ul { padding-left: 20px; margin: 14px 0; }
    .evidence { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 270px), 1fr)); gap: 12px; }
    section { background: #f4f6f2; border-radius: 8px; padding: 14px; overflow-wrap: anywhere; }
    section p + p { margin-top: 8px; }
    .body { white-space: pre-wrap; }
    .meta { font-size: .875rem; }
    form { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 18px; }
    button { font: inherit; cursor: pointer; border: 1px solid #245547; border-radius: 6px; padding: 8px 14px; }
    button[value=confirmed] { background: #245547; color: white; }
    button[value=dismissed] { background: white; color: #245547; }
"""


def _source(record):
    source = record["source"]
    return f'{escape(source["file"])} · line {escape(str(source["line"]))}'


def _shared_email_note(match, ticket):
    """Warn that one email may cover several tickets, without assuming that only one is right."""
    names = match["candidate_ticket_ids"]
    if len(names) == 2:
        listed = f"both {names[0]} and {names[1]}"
    else:
        listed = f"{', '.join(names[:-1])}, and {names[-1]}"
    work = "request"
    if match["basis"] == "job_date_location_and_work":
        _, equipment, action = _work_details(ticket["description"])
        work = f"{equipment.split()[-1]} {action}"
    return (
        f"{match['email_id']} may apply to {listed}. Check whether these tickets cover separate work "
        f"for the same {work} or overlap before adding their hours."
    )


def _title_words(order):
    return set(re.findall(r"\w+", order["title"].lower()))


def _possible_replacements(flag, orders):
    """Pair each rejected or void match with live requests whose title repeats all of its words."""
    by_id = {order["change_order_id"]: order for order in orders if order["job_id"] == flag["job_id"]}
    pairs = []
    for match in flag["change_request_matches"]:
        cited = by_id.get(match["change_order_id"])
        # Titles of one or two words are too generic to suggest the same work.
        if cited is None or cited["status"] not in INACTIVE_STATUSES or len(_title_words(cited)) < 3:
            continue
        pairs.extend(
            (cited, order) for order in by_id.values()
            if order["status"] not in INACTIVE_STATUSES and _title_words(cited) <= _title_words(order)
        )
    return pairs


def _replacement_note(ticket, cited, order):
    link = "cites" if ticket["change_order_id"] else "matches"
    outcome = "was rejected" if cited["status"] == "rejected" else "is marked void"
    price = " at a revised price" if order["requested_amount"] != cited["requested_amount"] else ""
    state = {"submitted": "is still pending", "draft": "is still a draft"}.get(order["status"], "is approved")
    return (
        f"{ticket['ticket_id']} {link} {cited['change_order_id']}, which {outcome}. "
        f"{order['change_order_id']} describes the same work{price} and {state}. "
        f"Check whether {order['change_order_id']} replaces {cited['change_order_id']} before billing these hours."
    )


def _live_state(order):
    return {"submitted": "is still pending", "draft": "is still a draft"}.get(order["status"], "is approved")


def _cited_for(ticket, order):
    return f"{ticket['ticket_id']} cites {order['change_order_id']}, which {_live_state(order)} for “{order['title']}”."


def _hours(ticket):
    return ticket["hours"].rstrip("0").rstrip(".")


def _partial_note(ticket, order, uncovered):
    """Ask about the work beyond the request without guessing how the hours split."""
    hours = _hours(ticket)
    share = "how much of the 1 hour belongs" if hours == "1" else f"how many of the {hours} hours belong"
    number = order["change_order_id"]
    if not uncovered:
        return (
            f"{_cited_for(ticket, order)} The ticket also mentions other work without describing it. "
            f"Ask what it was, and {share} to it, before billing."
        )
    # The matcher lists a clause only when it adds a known item.
    items = [_added_item(clause) for clause in uncovered]
    if len(items) == 1 and (FEED.fullmatch(items[0]) or items[0] in ("panel", "panels")):
        action = "running" if FEED.fullmatch(items[0]) else "installing"
        new = "new" if items[0].endswith("s") else "a new"
        return (
            f"{_cited_for(ticket, order)} The ticket also describes {action} {new} {items[0]}. "
            f"Check whether that work was covered by {number}, and {share} to it, before billing."
        )
    phrases = []
    for clause, item in zip(uncovered, items):
        action = "moved" if re.search(r"\b(?:moved|relocated)\b", clause) else "added"
        article = "" if item.endswith("s") else "an " if action == "added" else "a "
        phrases.append(f"{article}{action} {item}")
    if len(items) > 1:
        approved, them = "that work was", "it"
    elif items[0].endswith("s"):
        approved, them = f"the {items[0]} were", "them"
    else:
        approved, them = f"the {items[0]} was", "it"
    return (
        f"{_cited_for(ticket, order)} The ticket also describes {' and '.join(phrases)} that {number} does not mention. "
        f"Check whether {approved} approved, and {share} to {them}, before billing."
    )


def _unverified_note(ticket, order):
    hours = _hours(ticket)
    which = "this 1 hour belongs" if hours == "1" else f"these {hours} hours belong"
    number = order["change_order_id"]
    return (
        f"{ticket['ticket_id']} cites {number}, which {_live_state(order)}, but the ticket does not describe the work. "
        f"Check that {which} to {number} before billing."
    )


def _suggested_requests(flag, ticket, orders):
    """Find live requests that share both the kind of work and the place when the cited one conflicts."""
    if not flag.get("conflicting_change_requests"):
        return []

    def shares_work_and_place(title):
        ours, theirs = (" ".join(text.lower().split()) for text in (ticket["description"], title))
        return _named(WORK_KINDS, ours) & _named(WORK_KINDS, theirs) and _places(ours) & _places(theirs)

    return [
        order for order in orders
        if order["job_id"] == flag["job_id"] and order["status"] not in INACTIVE_STATUSES
        and shares_work_and_place(order["title"])
    ]


def _card(index, flag, ticket, emails, status, token, orders=()):
    # A report from a newer matcher can hold reasons this screen has no wording for.
    reasons = [REASONS.get(reason, reason.replace("_", " ").capitalize()) for reason in flag["reasons"]]
    unverified_rows = flag.get("unverified_change_requests", [])
    partial_rows = flag.get("partial_change_requests", [])
    fallback = UNVERIFIED if unverified_rows else UNNAMED if partial_rows else NO_EVIDENCE
    reasons = "".join(f"<li>{escape(reason)}</li>" for reason in reasons or [fallback])
    dismiss = "Dismiss flag" if flag["flag"] else "Dismiss ticket"
    reference = ticket["change_order_id"]
    ticket_reference = f"<p>Referenced change request {escape(reference)}</p>" if reference else ""
    state = STATUSES.get(status, "Needs review")
    state_class = "status resolved" if status else "status"
    evidence = []
    matches = flag["change_request_matches"]
    by_id = {order["change_order_id"]: order for order in orders if order["job_id"] == flag["job_id"]}
    conflicts = [by_id[row["change_order_id"]] for row in flag.get("conflicting_change_requests", [])]
    missing_request = ""
    if not matches and not conflicts and not unverified_rows and not partial_rows:
        missing_request = "<p>No matching change request found in the imported log.</p>"
    # Repeat the crew's words next to the cited request so the two can be compared.
    work = f"<p><strong>{escape(ticket['description'])}</strong></p>" if conflicts or partial_rows else ""
    for order in (by_id[row["change_order_id"]] for row in unverified_rows):
        evidence.append(f"""
            <section>
              <h3>Cited change request · {escape(order["change_order_id"])}</h3>
              <p><strong>{escape(order["title"])}</strong></p>
              <p>{escape(order["status"].capitalize())}</p>
              <p>{escape(_unverified_note(ticket, order))}</p>
              <p class="meta">{_source(order)}</p>
            </section>
        """)
    for order in (by_id[row["change_order_id"]] for row in partial_rows):
        evidence.append(f"""
            <section>
              <h3>Partial match · {escape(order["change_order_id"])}</h3>
              <p><strong>{escape(order["title"])}</strong></p>
              <p>{escape(order["status"].capitalize())}</p>
              <p>{escape(_partial_note(ticket, order, flag["uncovered_work"]))}</p>
              <p class="meta">{_source(order)}</p>
            </section>
        """)
    suggestions = _suggested_requests(flag, ticket, orders)
    for order in conflicts:
        note = (
            f"{_cited_for(ticket, order)} The ticket describes different work. "
            "Check the change-order number before billing these hours."
        )
        # The suggestion below carries the full note, so do not repeat it here.
        note = "" if suggestions else f"<p>{escape(note)}</p>"
        evidence.append(f"""
            <section>
              <h3>Cited change request · {escape(order["change_order_id"])}</h3>
              <p><strong>{escape(order["title"])}</strong></p>
              <p>{escape(order["status"].capitalize())}</p>
              {note}
              <p class="meta">{_source(order)}</p>
            </section>
        """)
    for order in suggestions:
        note = (
            f"{_cited_for(ticket, conflicts[0])} The ticket describes work that fits {order['change_order_id']}, "
            f"“{order['title']}”. Check which number is correct before billing these hours."
        )
        evidence.append(f"""
            <section>
              <h3>Possible match · {escape(order["change_order_id"])}</h3>
              <p><strong>{escape(order["title"])}</strong></p>
              <p>{escape(order["status"].capitalize())}</p>
              <p>{escape(note)}</p>
              <p class="meta">{_source(order)}</p>
            </section>
        """)
    for match in matches:
        request_status = match.get("status", "Status unavailable").capitalize()
        evidence.append(f"""
            <section>
              <h3>Matched change request · {escape(match["change_order_id"])}</h3>
              <p>{escape(request_status)}</p>
              <p class="meta">{_source(match)}</p>
            </section>
        """)
    for cited, order in _possible_replacements(flag, orders):
        evidence.append(f"""
            <section>
              <h3>Possible replacement · {escape(order["change_order_id"])}</h3>
              <p>{escape(order["status"].capitalize())}</p>
              <p>{escape(_replacement_note(ticket, cited, order))}</p>
              <p class="meta">{_source(order)}</p>
            </section>
        """)
    for match in flag["email_matches"]:
        email = emails[flag["job_id"], match["email_id"]]
        candidates = match["candidate_ticket_ids"]
        ambiguity = ""
        if len(candidates) > 1:
            ambiguity = f"<p>{escape(_shared_email_note(match, ticket))}</p>"
        evidence.append(f"""
            <section>
              <h3>Possible email match · {escape(email["email_id"])}</h3>
              <p class="meta">{escape(email["sent_date"])} · {escape(email["sender"])}</p>
              <p><strong>{escape(email["subject"])}</strong></p>
              <p class="body">{escape(email["body"])}</p>
              <p>{escape(MATCH_BASES[match["basis"]])}</p>
              {ambiguity}
              <p class="meta">{_source(email)}</p>
            </section>
        """)
    return f"""
        <article class="card" id="ticket-{index}">
          <div class="card-head">
            <h2>{escape(ticket["description"])}</h2>
            <span class="{state_class}">{state}</span>
          </div>
          <p class="meta">Job {escape(flag["job_id"])} · Ticket {escape(flag["ticket_id"])}</p>
          <ul>{reasons}</ul>
          <div class="evidence">
            <section>
              <h3>Crew time ticket</h3>
              {work}
              <p>{escape(ticket["work_date"])} · {escape(ticket["hours"])} hours</p>
              {ticket_reference}
              {missing_request}
              <p class="meta">{_source(ticket)}</p>
            </section>
            {"".join(evidence)}
          </div>
          <form method="post" action="/decision">
            <input type="hidden" name="ticket" value="{index}">
            <input type="hidden" name="token" value="{token}">
            <button name="status" value="confirmed">Confirm possible extra work</button>
            <button name="status" value="dismissed">{dismiss}</button>
          </form>
        </article>
    """


def review_server(report, database, port):
    """Bind the review queue to localhost and store decisions per report."""
    flagged = [decision for decision in report["reconciliation"] if decision["flag"]]
    unresolved = [
        decision for decision in report["reconciliation"]
        if not decision["flag"] and decision.get("needs_review")
    ]
    # Saved decisions use the position in this list, so flagged tickets keep the leading positions.
    queue = flagged + unresolved
    tickets = {(row["job_id"], row["ticket_id"]): row for row in report["time_tickets"]}
    emails = {(row["job_id"], row["email_id"]): row for row in report.get("emails", [])}
    report_key = sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
    token = token_urlsafe()

    with closing(sqlite3.connect(database)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS decisions (
                report TEXT NOT NULL, ticket INTEGER NOT NULL, status TEXT NOT NULL,
                PRIMARY KEY (report, ticket)
            )
        """)

    class ReviewHandler(BaseHTTPRequestHandler):
        def _local_host(self):
            return self.headers.get("Host") in {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            }

        def do_GET(self):
            if not self._local_host():
                self.send_error(403)
                return
            if self.path != "/":
                self.send_error(404)
                return

            with closing(sqlite3.connect(database)) as db:
                statuses = dict(db.execute(
                    "SELECT ticket, status FROM decisions WHERE report = ?", (report_key,)
                ))
            cards = [
                _card(
                    index, flag, tickets[flag["job_id"], flag["ticket_id"]], emails, statuses.get(index), token,
                    report.get("change_orders", []),
                )
                for index, flag in enumerate(queue)
            ]
            if unresolved:
                cards.insert(len(flagged), '<h2 class="group">Not enough information to decide</h2>')
            pending = len(queue) - len(statuses)
            page = f"""<!doctype html>
            <html lang="en"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>Change-order review</title><style>{STYLE}</style></head>
            <body><main>
              <h1>Change-order review</h1>
              <p class="summary">{pending} to review · {len(statuses)} decided</p>
              {"".join(cards) or '<p class="card">No tickets to review in this report.</p>'}
            </main></body></html>""".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(page)

        def do_POST(self):
            if not self._local_host():
                self.send_error(403)
                return
            if self.path != "/decision":
                self.send_error(404)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    raise ValueError
                form = parse_qs(self.rfile.read(size).decode())
                index = int(form["ticket"][0])
                status = form["status"][0]
                if not 0 <= index < len(queue) or status not in STATUSES:
                    raise ValueError
            except (KeyError, ValueError):
                self.send_error(400, "Invalid decision")
                return
            if form.get("token") != [token]:
                self.send_error(403)
                return

            with closing(sqlite3.connect(database)) as db, db:
                db.execute("""
                    INSERT INTO decisions (report, ticket, status) VALUES (?, ?, ?)
                    ON CONFLICT (report, ticket) DO UPDATE SET status = excluded.status
                """, (report_key, index, status))
            self.send_response(303)
            self.send_header("Location", f"/#ticket-{index}")
            self.end_headers()

    return ThreadingHTTPServer(("127.0.0.1", port), ReviewHandler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="JSON snapshot generated with --reconcile")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        if not isinstance(report, dict) or not isinstance(report.get("reconciliation"), list):
            raise ValueError("Generate the report with --reconcile before opening it for review.")
        database = args.report.with_suffix(".reviews.sqlite3")
        with review_server(report, database, args.port) as server:
            print(f"Review at http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Review failed: {error}\n")


if __name__ == "__main__":
    main()
