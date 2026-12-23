"""Check crew-note wording written before the crew-note rule first ran. Misses are kept as found."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from change_order_tool.matcher import _crew_reports_extra_work

NOTES = (
    (True, "Relocated panel feed, requested by the architect"),
    (True, "Owner requested additional lighting, installed two cans in hallway"),
    (True, "Client wanted another receptacle by the sink, put it in"),
    (True, "Swapped dimmers for smart switches per GC"),
    (True, "Installed additional exit sign, GC foreman told us to"),
    (True, "Tenant asked us to add a data drop, added it same day"),
    (False, "GC asked us to finish second floor first"),
    (False, "Superintendent asked for updated schedule"),
    (False, "Installed new panel per drawings. GC asked for access to the room"),
    (False, "Moved material to second floor, GC asked for the space"),
    (False, "Owner asked about lead times"),
    (False, "Pulled new wire per plan"),
)

for expected, note in NOTES:
    actual = _crew_reports_extra_work(note)
    print(f"{'ok   ' if actual == expected else 'WRONG'} expected {expected}, got {actual}: {note}")
