# Evaluation on a synthetic job

Job E-2511 has eight time tickets. We agreed on every label and committed them (`1102787`) before running the matcher. The labels and CSV files have not changed since.

| Measure | First run | Crew-note fix | Card notes |
| --- | --- | --- | --- |
| Tickets fully matching labels | 7 of 8 | 8 of 8 | 8 of 8 |
| Extra work not flagged | 1 of 4 | 0 of 4 | 0 of 4 |
| Routine work flagged | 0 of 4 | 0 of 4 | 0 of 4 |
| No evidence either way | 3 | 2 | 2 |
| Tickets in the queue | 6 | 6 | 6 |
| Card notes shown | 0 of 3 | 0 of 3 | 3 of 3 |

The crew-note fix changed only TT-103. It moved from “No evidence either way” to possible extra work. The card-note change did not touch the matcher.

## Where the crew-note rule still struggles

The rule needs both an outside request and a specific addition or change to the work. We wrote 12 more notes before running it and have not tuned it to them. It got 6 of 12 right.

- It missed 4 of 6 notes that describe extra work, such as “Swapped dimmers for smart switches per GC.” With no change order or email, these tickets go to “No evidence either way.”
- It wrongly flagged 2 of 6 routine notes, such as “Installed new panel per drawings. GC asked for access to the room.”

## Limits

- Eight tickets show specific mistakes. They do not support an accuracy rate.
- The cases were written by someone who knew the rules, and the fixes were made with these cases in view.
- “At owner request” flags a ticket on its own, so “Cleaned up at owner request” would be flagged.
- Any change-order number in the log clears a ticket unless that request is rejected or void, even when it covers unrelated work. This job does not test that.
- A possible replacement appears only when its title repeats every word of the rejected or void request's title.
- The buttons only confirm possible extra work or dismiss the flag. Neither fits a ticket whose work is approved but whose change-order number is wrong. Revisit this after the E-2512 baseline.

## Questions for the subcontractor walkthrough

- Can you decide on each ticket from what is on the card? What would you still look up?
- How do you track a change request that is rejected and later resubmitted?
- Would you trust a crew note that says “per base scope”?
- Does “at owner request” usually mean extra work?

## Rerun

    python3 evaluation/score.py evaluation/job_e2511
    python3 evaluation/crew_notes.py

The saved results are in `job_e2511/baseline.txt`, `job_e2511/after_crew_note_fix.txt`, `job_e2511/after_card_notes.txt`, and `crew_notes_result.txt`.
