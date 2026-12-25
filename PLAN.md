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

## Next: hours prompt

Add the hours question to the new feed and new panel cards. Commit the wording checks first.

> The ticket also describes running a new feed. Check whether that work was covered by CO-201, and how many of the 7 hours belong to it, before billing.

- “Ran feed to a new panel” asks only about the feed and its hours. The note does not say who installed the panel.
- A ticket with two added items keeps naming both and asking about their hours together.
- The TT-204 note stays exactly as it is.
- Ticket decisions stay the same in both jobs.

## Later

1. Widen the vocabulary. Unknown words caused most of the missed wrong change-order numbers. An unfamiliar word must never count as a mismatch.
2. Rework the buttons. “Confirm possible extra work” does not fit a wrong change-order number, and there is no way to mark a ticket as waiting on an answer.
3. Run the walkthrough with someone who prepares billing at an electrical contractor, using `evaluation/facilitator_sheet.md`.
