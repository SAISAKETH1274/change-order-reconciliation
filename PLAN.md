# Plan

Start with `README.md` for how the tool works and `evaluation/README.md` for results and known gaps.

## How we work

- Agree on the expected outcome, commit it, and only then change a rule. Do not tune a rule to its fresh checks after seeing the results.
- Keep the labels (`evaluation/job_*/cases.json`) and the job CSV files frozen.
- Make one change per commit. Keep matcher changes and card wording separate.
- After each change, run the checks below and confirm that ticket decisions move only where expected.
- Record misses and lucky passes in `evaluation/README.md`, not only improvements.
- Work on `evaluation-work`. Move `main` by fast-forward once a change is approved.

## Checks

    python3 -m unittest discover -s tests
    python3 evaluation/score.py evaluation/job_e2511 | diff - evaluation/job_e2511/after_card_notes.txt
    python3 evaluation/score.py evaluation/job_e2512 | diff - evaluation/job_e2512/after_partial_card.txt

No output from the two `diff` commands means that nothing changed. E-2511 has six tickets in the queue and E-2512 has four. `evaluation/README.md` lists the fresh checks.

## Where things are

- `change_order_tool/importer.py` validates the CSV files.
- `change_order_tool/matcher.py` decides which tickets to flag or send to review.
- `change_order_tool/review.py` serves the review queue and writes the card wording.
- `evaluation/` holds the frozen jobs, fresh checks, saved results, and walkthrough sheet.

## Later

1. Rework the buttons. “Confirm possible extra work” does not fit a wrong change-order number, and there is no way to mark a ticket as waiting on an answer.
2. Run the walkthrough with someone who prepares billing at an electrical contractor, using `evaluation/facilitator_sheet.md`.
3. Close the remaining vocabulary gaps listed under “Wider vocabulary” in `evaluation/README.md`, such as “hooked up” and “VFD.” An unfamiliar word must never count as a mismatch.
