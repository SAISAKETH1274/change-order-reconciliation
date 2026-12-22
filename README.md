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

## Tests

    python3 -m unittest discover -s tests -v

The examples are synthetic. Keep contractor records in a local ignored directory such as local-data/.
