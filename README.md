# Change-order reconciliation

A tool for small construction subcontractors to reconcile extra work before billing. The first milestone imports a change-order log and time tickets into a single validated snapshot.

## Run the synthetic example

Use Python 3.9 or newer. The importer uses the Python standard library.

    mkdir -p out
    python3 -m change_order_tool --log examples/change_orders.csv \
      --tickets examples/time_tickets.csv --output out/import.json

The command imports three change orders and five time tickets from a fictional electrical job. It records the source file name and starting line number for each CSV record so a reviewer can trace it back. An absent ticket reference becomes null in JSON. The reference to CO-009 remains in the snapshot even though the example log lacks that number. A blank reference can mean base-scope work or possible extra work, which makes it useful input for reconciliation.

## CSV format

| File | Columns |
| --- | --- |
| Change-order log | job_id, change_order_id, title, status, requested_amount |
| Time tickets | job_id, ticket_id, work_date, description, hours, change_order_id |

The importer accepts UTF-8 CSVs, including a UTF-8 BOM, with a header. Columns can appear in any order. IDs remain strings and must be unique within a job and file. Valid change-order statuses are draft, submitted, approved, rejected, and void. Use YYYY-MM-DD dates, nonnegative amounts, and positive hours. Amounts and hours are serialized as decimal strings. The only optional cell is the time ticket's change_order_id.

Invalid input reports the file and line. The output directory must exist. Each successful run replaces the output with a complete snapshot.

## Tests

    python3 -m unittest discover -s tests -v

The examples are synthetic. Keep contractor records in a local ignored directory such as local-data/.
