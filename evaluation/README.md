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

The queue heading “No evidence either way” was later renamed “Not enough information to decide.” The results above, the scorer, and the saved result files keep the original name.

## Where the crew-note rule still struggles

The rule needs both an outside request and a specific addition or change to the work. We wrote 12 more notes before running it and have not tuned it to them. It got 6 of 12 right.

- It missed 4 of 6 notes that describe extra work, such as “Swapped dimmers for smart switches per GC.” With no change order or email, these tickets go to “Not enough information to decide.”
- It wrongly flagged 2 of 6 routine notes, such as “Installed new panel per drawings. GC asked for access to the room.”

## Limits

- Eight tickets show specific mistakes. They do not support an accuracy rate.
- The cases were written by someone who knew the rules, and the fixes were made with these cases in view.
- “At owner request” flags a ticket on its own, so “Cleaned up at owner request” would be flagged.
- This job does not test a valid change-order number that covers different work. Job E-2512 does.
- A possible replacement appears only when its title repeats every word of the rejected or void request's title.
- The buttons only confirm possible extra work or dismiss the flag. Neither fits a ticket whose work is approved but whose change-order number is wrong. Revisit this after the E-2512 baseline.

## Second job: valid numbers that cover different work

Job E-2512 has five tickets that cite approved change orders. It targets one known gap, so its scores are not an overall accuracy figure. The labels were committed (`d5c4bec`) before the first run.

| Measure | First run | Conflict rule | Cited request on card | Possible match on card | Vague-note rule | Vague-note card | Partial-coverage rule | Partial-coverage card |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tickets fully matching labels | 1 of 5 | 3 of 5 | 3 of 5 | 3 of 5 | 4 of 5 | 4 of 5 | 5 of 5 | 5 of 5 |
| Flags raised | 0 of 3 | 2 of 3 | 2 of 3 | 2 of 3 | 2 of 3 | 2 of 3 | 3 of 3 | 3 of 3 |
| Routed to review | 0 of 1 | 0 of 1 | 0 of 1 | 0 of 1 | 1 of 1 | 1 of 1 | 1 of 1 | 1 of 1 |
| Suggestions shown | 0 of 1 | 0 of 1 | 0 of 1 | 1 of 1 | 1 of 1 | 1 of 1 | 1 of 1 | 1 of 1 |
| Card notes shown | 0 of 4 | 0 of 4 | 1 of 4 | 2 of 4 | 2 of 4 | 3 of 4 | 3 of 4 | 4 of 4 |
| Tickets in the queue, 4 expected | 0 | 2 | 2 | 2 | 3 | 3 | 4 | 4 |

The rule flags a cited request only when the kind of work and the place both clearly differ. It changed TT-201 and TT-203 and no other ticket in either job.

We wrote 12 fresh pairs and their desired outcomes (`45139f4`) before the rule existed. It got 6 right.

- It caught 1 of 6 real mismatches. Two misses differ in only one of work or place, which is the known cost of requiring both. The other three name work or places missing from the word lists, such as a loading dock, an exhaust fan, and an EV charger.
- It left 5 of 6 matching pairs clear. It wrongly flagged “Ran feed from electrical room panel for new cans” against the lobby lights request, because it does not know that “cans” are lights and reads the panel's room as the work location. The room a feed comes from can differ from the place where the work happens. Never treat an unfamiliar term as a mismatch.

### Feed-source fix

The matcher now ignores a place that follows “from” in a note about a feed, circuit, or other supply. The wrong flag above cleared, which moves that set to 7 of 12. No ticket changed in either job.

We wrote nine new pairs and their desired outcomes (`b824259`) before the fix. It got 7 right. All four real mismatches still flag, including “Removed outlets from break room,” where “from” names the work location. Two notes are still wrongly flagged because they name the source another way: “Fed new pendants out of the server room panel” and “Homerun back to electrical room panel for new sconces.”

### Work-location fix

The matcher now also recognizes “out of,” “off,” “tied into,” and homeruns, which end at the source. Work on the panel itself, or removing something from a room, still counts that room as the place of work. Both notes above now clear, which moves that set to 9 of 9. Every decision in both jobs stayed the same.

We wrote 14 new pairs and their desired outcomes (`9f86947`) before the fix. The old rule got 9 right and the new one got all 14. The notes use common phrasing, so other ways of naming a source may still be misread.

### Vague-note rule

A cited ticket goes to review when its note names no work. The rule checks that every word is filler, a place, or the cited number, so an unfamiliar word keeps the ticket clear. It changed TT-205 and no other ticket in either job.

We wrote 12 notes and their desired outcomes (`b8b9fc8`) before the rule existed. It got 11 right. It cleared “Worked with Mike” because it does not know that “Mike” is a person. All five notes that name work stayed clear. These notes are short and simple, so real crew notes may do worse.

### Partial-coverage rule

A ticket is flagged when one part of its note fits the cited request and a separate part adds a different kind of work. If the note mentions extra work without naming it, the ticket goes to review without a flag. The rule changed TT-204 and no other ticket in either job.

We wrote 16 notes and their desired outcomes (`a5c5d43`) before the rule existed. It got 14 right.

- It missed two of seven notes with separate work. It does not know “EV charger,” and it knows “card readers” and “badge readers” but not “readers” alone.
- All seven notes that should clear did. One was luck: “Hung readers at east door and added an outlet to power them” cleared because “readers” was not recognized, not because the outlet serves the readers.
- Work of the same kind as the request is not separated, so an outlet added on a circuits request would clear.

A later fix corrected how the card names added work. “Ran a new feed from the existing panel” now asks about the feed, not the panel where it starts. A new panel is flagged even when it serves the covered lights, while a circuit or feed that serves them still clears. We wrote nine notes with their outcomes and card wording (`89efadb`) before the fix. The old version got 4 right and the new one got all 9. Every decision in both jobs stayed the same.

The feed and panel cards now also ask how many of the ticket's hours belong to that work. “Ran feed to a new panel” asks only about the feed, because the note does not say who installed the panel. We wrote ten notes with their card wording (`77b1665`) before the change. The old wording got 4 right and the new one got all 10. The ticket decisions in these notes were already right, and the matcher did not change. Five expectations in the earlier nine-note set were extended to include the hours question, and its saved results are kept as they were. Every decision in both jobs stayed the same.

### Wider vocabulary

The matcher now knows EV chargers, exhaust fans, and loading docks. It reads “cans” as lights and “readers” as access control only when nearby words support it, such as “hung cans” or “readers at the east door.” Trash cans, cans of paint, and meter readers stay unknown.

We wrote 14 notes and their desired outcomes (`309d6b5`) before the change. The old rules cleared all 14 and got 5 right. The new ones got 13. Every decision in both jobs stayed the same.

- It missed “Programmed the VFD in the server room.” We left “VFD” out of this round on purpose, and an unknown word never counts as a mismatch.
- “Worked on the ZR unit in the server room” stays clear, as it should.
- Most of these words came from earlier misses, so 13 of 14 shows that known gaps closed. It does not show how the matcher handles new words.
- “Hung readers at the east door and added an outlet to power them” now clears because the outlet serves the readers. The same note with “an outlet by the window” flags.
- Extra notes tried before the commit showed that “an outlet to power the readers” and “a circuit to the cans” would be wrongly flagged. The rule was corrected and unit tests cover the wording for cans. These notes are not part of the 14.

Three earlier misses also cleared up. The first set of cited pairs moved from 7 to 9 of 12, and the partial-coverage notes from 14 to 15 of 16. Their saved results are kept as they were.

Known gaps:

- “Finished lobby lights then hooked up an EV charger” is still missed, because “hooked up” is not a known way to add work.
- “Unloaded panels at the loading dock” is flagged against a lobby lights request, although a delivery may not be separate work.
- A note that gives only the loading dock, such as “Worked at the loading dock,” now goes to review like any other place without work.
- The card writes “ev charger” in lowercase.

All five labels now match, but every rule was written with these five tickets in view. The fresh checks are the better guide to how the rules handle new wording.

## Questions for the subcontractor walkthrough

- Can you decide on each ticket from what is on the card? What would you still look up?
- How do you track a change request that is rejected and later resubmitted?
- Would you trust a crew note that says “per base scope”?
- Does “at owner request” usually mean extra work?

## Rerun

    python3 evaluation/score.py evaluation/job_e2511
    python3 evaluation/crew_notes.py
    python3 evaluation/score.py evaluation/job_e2512
    python3 evaluation/cited_conflicts.py
    python3 evaluation/cited_conflicts.py evaluation/fresh_feed_sources.json
    python3 evaluation/cited_conflicts.py evaluation/fresh_vague_notes.json
    python3 evaluation/cited_conflicts.py evaluation/fresh_work_locations.json
    python3 evaluation/partial_coverage.py
    python3 evaluation/partial_coverage.py evaluation/fresh_added_feeds.json
    python3 evaluation/partial_coverage.py evaluation/fresh_hours_prompt.json
    python3 evaluation/partial_coverage.py evaluation/fresh_vocabulary.json

The saved results are in `job_e2511/baseline.txt`, `job_e2511/after_crew_note_fix.txt`, `job_e2511/after_card_notes.txt`, and `crew_notes_result.txt`.
