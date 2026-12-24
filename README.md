# Change-order reconciliation

A tool for small construction subcontractors to reconcile extra work before billing. The importer combines a change-order log, time tickets, and selected emails into a single validated snapshot.

## Run the synthetic example

Use Python 3.9 or newer. The importer uses the Python standard library.

    mkdir -p out
    python3 -m change_order_tool --log examples/change_orders.csv \
      --tickets examples/time_tickets.csv --emails examples/emails.csv \
      --output out/import.json

The command imports three change orders, five time tickets, and one email from a fictional electrical job. It records the source file name and starting line number for each CSV record so a reviewer can trace it back. An absent ticket reference becomes null in JSON. The reference to CO-009 remains in the snapshot even though the example log lacks that number. Omit `--emails` for a snapshot containing just the log and time tickets.

[Labeled cases](examples/labeled_cases.json) records the expected outcomes for future matching tests. The break room floor outlet move in TT-020 is a flag because EM-001 requests the work and the log has no matching change request. TT-021 is a negative control because it records base-scope fixture installation. The importer stores source records, and the labels capture the expected matches and flags separately.

## CSV format

| File | Columns |
| --- | --- |
| Change-order log | job_id, change_order_id, title, status, requested_amount |
| Time tickets | job_id, ticket_id, work_date, description, hours, change_order_id |
| Selected emails | job_id, email_id, sent_date, sender, subject, body |

The importer accepts UTF-8 CSVs, including a UTF-8 BOM, with a header. Columns can appear in any order. IDs remain strings and must be unique within a job and file. Valid change-order statuses are draft, submitted, approved, rejected, and void. Use YYYY-MM-DD dates, nonnegative amounts, and positive hours. Amounts and hours are serialized as decimal strings. The only optional cell is the time ticket's change_order_id.

Invalid input reports the file and line. The output directory must exist. Each successful run replaces the output with a complete snapshot.

## Reconcile the synthetic example

Run the matcher by adding `--reconcile` to the example command. The output includes one decision per ticket, with reasons and source locations for any supporting email or change request. The sample flags TT-020 for the requested outlet move and TT-022 because the crew mentions the owner's request and the referenced CO-009 is missing from the log.

A rejected or void change order does not clear a ticket. If every matching change order is rejected or void, the ticket is flagged with `change_request_rejected` or `change_request_void`. Draft, submitted, and approved change orders clear the ticket. Each match in the output includes the change order's status.

A cited change order does not clear a ticket when both the kind of work and the place clearly differ. The ticket is flagged with `cited_change_request_covers_different_work`, and the cited request is listed under `conflicting_change_requests`. Both texts must name a known kind of work and a known place. Missing detail, unfamiliar wording, or a difference in only one of the two does not count as a conflict, so some wrong references still clear. A room that only says where power comes from, such as “fed out of the server room panel,” is not treated as the place of work.

A cited change order also does not clear a ticket whose note names no work, such as “Continued work from yesterday.” That ticket has `needs_review` set to true and no flag, and the request is listed under `unverified_change_requests`. A note with any word the rule does not recognize is not treated as vague.

A ticket can also describe more than its change order covers. When one part of the note fits the cited request and a separate part adds a different kind of work, the ticket is flagged with `work_not_covered_by_cited_change_request`. The request is listed under `partial_change_requests` and the added work under `uncovered_work`. If the note mentions extra work without naming it, the ticket goes to review without a flag.

A ticket with no flag, no matching change order, and no “per base scope” crew note has `needs_review` set to true. The rules found nothing either way, so a person should check it. Its `flag` stays false and its `reasons` stay empty.

The rules use explicit IDs within the same job when available. For contextual email matches, the first version recognizes moves involving a small set of electrical items and locations. It requires a request phrase and a ticket dated within three days of the email, including the same day. It treats “floor box” and “floor outlet” as the same item. If several tickets fit the same email, the report includes all candidate ticket IDs so a reviewer can check the link. Change-order titles can match by location and work because the current log has no date column.

Crew notes can supply evidence on their own when they include phrases such as “extra work” or “at owner request.” They also count when they include both a request from someone outside the crew, such as the owner or GC, and a specific addition or change to the work. A request about timing or cleanup does not count on its own. These phrase rules can miss paraphrases and misread context. A flag identifies a ticket for review. The input files contain no billing records.

## Review flagged tickets locally

    mkdir -p out
    python3 -m change_order_tool --log examples/change_orders.csv \
      --tickets examples/time_tickets.csv --emails examples/emails.csv \
      --reconcile --output out/reconciliation.json
    python3 -m change_order_tool.review out/reconciliation.json

Open [the review queue](http://127.0.0.1:8000) while the server is running. Each flagged ticket shows the reason for review and where to find the source records. Tickets with `needs_review` set appear after the flagged ones, under “Not enough information to decide.” Choose **Confirm possible extra work** to mark the ticket for follow-up, or **Dismiss flag** to close it. The second button reads **Dismiss ticket** when there is no flag. Either decision can be changed from the same card.

When a flagged ticket matches a rejected or void request, the card shows the request ID, status, and source row. When a cited request appears to cover different work, the card shows its title, status, and source row next to the crew’s description. If another live request on the job shares both the kind of work and the place, the card shows it separately as a possible match to verify.

If a draft, submitted, or approved request repeats all the words of its title, the card also shows that request as a possible replacement to verify before billing. Titles worded differently are not linked. When one email fits several tickets, each card names them all and asks whether their hours overlap.

Generate a fresh report with `--reconcile` to apply these rules to an earlier import.

Decisions are saved in a local SQLite file next to the report and survive a server restart. A changed report starts a fresh queue so prior decisions apply only to the evidence reviewed. Use `--port` to choose another port. The server binds to localhost for single-user review.

## Tests

    python3 -m unittest discover -s tests -v

The examples are synthetic. Keep contractor records in a local ignored directory such as local-data/.
