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

# Conduit is left out because it can serve any of these, so on its own it never shows a conflict.
WORK_KINDS = {
    "lighting": r"(?:can )?light(?:s|ing)?|fixtures?|luminaires?|dimmers?",
    "power": r"outlets?|receptacles?|circuits?|panels?|floor box(?:es)?|feeders?",
    "access control": r"access control|(?:card|badge|door) readers?",
    "data": r"data (?:drops?|outlets?)|network drops?|fiber",
    "cameras": r"cameras?",
    "fire alarm": r"fire alarm",
    "grounding": r"grounding",
    "ev charging": r"(?:ev|electric vehicle|car) charg(?:ers?|ing(?: stations?)?)",
    "ventilation": r"exhaust fans?",
}
# "Cans" and "readers" count only when the words around them show lights or door hardware.
# Only these words may come between, so "hung trash cans" and "installed meter readers" stay unknown.
_SUPPORTED = (
    r"\b(?:(?:hung|installed|mounted|wired|trimmed|terminated|replaced|swapped|changed|put in)(?: (?:out|up))?"
    # "Added an outlet to power the readers" must still read as serving them.
    r"|(?:outlets?|receptacles?|circuits?|feeds?|feeders?|power|conduit|pipe)"
    r" (?:for|to(?: (?:power|feed|serve))?|feeding|powering|serving))"
    r"(?: (?:the|a|an|new|old|existing|additional|more|one|two|three|four|five|six|\d+))*"
)
CANS = re.compile(
    rf"(?P<lead>{_SUPPORTED}|\brecessed) cans\b(?! (?:of|for (?:the )?(?:trash|garbage|recycling))\b)"
)
READERS = re.compile(
    rf"(?P<lead>{_SUPPORTED}) readers?\b"
    r"|(?<!meter )\breaders?(?= (?:at|on|by|for) (?:the )?(?:\w+ ){0,2}(?:doors?|entrance|entry|gate)\b)"
)
PLACES = {
    "lobby": r"lobby|reception|front (?:desk|entrance|door)|main entrance",
    "server room": r"server room|it room|data room|idf|mdf",
    "break room": r"break ?room|lunch ?room",
    "conference room": r"(?:conference|meeting) room",
    "electrical room": r"electrical room",
    "parking": r"parking (?:lot|garage)|garage",
    "roof": r"roof",
    "loading dock": r"loading docks?",
}
DIRECTIONAL_PLACE = re.compile(r"\b(north|south|east|west)(?: side)? (entrance|entry|door|corridor|hallway)\b")

_ANY_PLACE = (
    rf"(?:{'|'.join(PLACES.values())}"
    r"|(?:north|south|east|west)(?: side)? (?:entrance|entry|door|corridor|hallway))"
)
SUPPLY = re.compile(r"\b(?:fed|feeds?|feeders?|power|circuits?|home ?runs?|tapped|tied)\b")
SUPPLY_ACTION = re.compile(r"\b(?:fed|ran|brought|tapped|tied)\b")
REMOVAL = re.compile(r"\b(?:removed|took out|demoed|demolished|disconnected)\b")
TAP = re.compile(r"\b(?:tapped|tied)\b")
HOMERUN = re.compile(r"\bhome ?runs?\b")
ROOM_REFERENCE = re.compile(rf"\b(from|out of|off of|off|into|to) (?:the )?{_ANY_PLACE}\b(?P<panel> panels?\b)?")


def _without_feed_sources(text):
    """Drop rooms that only say where power comes from, so they are not read as the place of work."""
    kept = []
    for sentence in re.split(r"[.;]", text):
        homerun = HOMERUN.search(sentence)
        # "Homerun to the panel" ends at the source, unless the note says it starts at a panel.
        starts_at_panel = any(m[1] == "from" and m["panel"] for m in ROOM_REFERENCE.finditer(sentence))
        reversed_run = homerun and not starts_at_panel

        def drop_source(match):
            before = sentence[:match.start()]
            removal = max((m.end() for m in REMOVAL.finditer(before)), default=None)
            # "Removed breakers from the electrical room panel" is work in that room.
            if removal is not None and not SUPPLY_ACTION.search(before, removal):
                return match.group()
            if match[1] in ("to", "into"):
                source = TAP.search(before) or (reversed_run and homerun.end() <= match.start())
            else:
                source = not reversed_run and (match["panel"] or SUPPLY.search(before))
            return " " if source else match.group()

        kept.append(ROOM_REFERENCE.sub(drop_source, sentence))
    return ". ".join(kept)


def _spell_out(text):
    """Give supported shorthand its full name, so the word lists never match "cans" or "readers" alone."""
    text = CANS.sub(lambda m: f"{m['lead']} can lights", text)
    return READERS.sub(lambda m: f"{m['lead']} door readers" if m["lead"] else "door readers", text)


def _named(patterns, text):
    text = _spell_out(text)
    # "Data outlet" is data work, so the longer name must hide the "outlet" inside it.
    data = re.compile(rf"\b(?:{WORK_KINDS['data']})\b")
    found = set()
    for name, pattern in patterns.items():
        searched = data.sub(" ", text) if name == "power" else text
        if re.search(rf"\b(?:{pattern})\b", searched):
            found.add(name)
    return found


def _places(text):
    text = _without_feed_sources(text)
    found = _named(PLACES, text)
    for direction, place in DIRECTIONAL_PLACE.findall(text):
        found.add(f"{direction} {'corridor' if place in ('corridor', 'hallway') else 'entrance'}")
    return found


def _clearly_different_work(description, title):
    """Return true only when both texts name a kind of work and a place, and neither overlaps."""
    first, second = (" ".join(text.lower().split()) for text in (description, title))
    pairs = ((_named(WORK_KINDS, first), _named(WORK_KINDS, second)), (_places(first), _places(second)))
    return all(ours and theirs and not ours & theirs for ours, theirs in pairs)


# Words that say when, where, or how long, without saying what was done.
FILLER = re.compile(
    r"\b(?:continu(?:e|ed|ing)|cont(?:'?d)?|work(?:ed|ing)?|finish(?:ed|ing)?|complet(?:e|ed)|started|wrapped|up"
    r"|same|as|from|the|a|an|of|on|in|at|to|and|all|more|still|this|that|it|per|here"
    r"|yesterday|today|before|previous|last|week|days?|hours?|job|site|task|ticket|foreman|crew"
    r"|mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:rs(?:day)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?"
    r"|(?:first|second|third|fourth|1st|2nd|3rd|4th) floor)\b"
)


def _names_no_work(description, reference):
    """Return true only when nothing is left after filler, so an unfamiliar word never counts as vague."""
    text = " ".join(description.lower().replace("\u2019", "'").split()).replace(reference.lower(), " ")
    text = DIRECTIONAL_PLACE.sub(" ", text)
    text = re.sub(rf"\b(?:{'|'.join(PLACES.values())})\b", " ", text)
    return re.search(r"\w", FILLER.sub(" ", text)) is None


CLAUSE_BREAK = re.compile(r"[,.;&]|\b(?:and|also|plus|then)\b")
NEW_WORK = re.compile(r"\b(?:added|installed|ran|mounted|pulled|wired|moved|relocated|put in)\b")
UNNAMED_WORK = re.compile(r"\b(?:extra|additional|other) (?:work|stuff|things|items)\b")
# "Added an outlet to power them" serves the work already named, so it is not separate.
SERVES_COVERED_WORK = re.compile(r"\b(?:for|to \w+|feeding|powering|serving) (?:them|it|these|those)\b")

FEED = re.compile(r"\b(?:feeders?|feeds?|home ?runs?)\b")
ADDED_ITEM = re.compile(rf"{FEED.pattern}|\b(?:{'|'.join(WORK_KINDS.values())})\b")
# "Ran a feed from the existing panel" adds the feed. The panel is only where it starts.
SOURCE_PANEL = re.compile(
    rf"\b(?:from|out of|off of|off|into) (?:the )?(?:existing )?(?:{_ANY_PLACE} )?panels?\b"
)
INSTALLED_PANEL = re.compile(r"\b(?:added|installed|mounted|put in) (?:(?:a|an|the|new|additional) )*(?:sub ?)?panels?\b")


def _added_item(clause):
    """Name what a clause adds, or return None when it adds nothing the matcher knows."""
    clause = SOURCE_PANEL.sub(" ", _spell_out(clause))
    action = NEW_WORK.search(clause)
    if action is None:
        return None
    item = ADDED_ITEM.search(clause, action.end()) or ADDED_ITEM.search(clause)
    return item and item.group()


def _beyond_request(description, title, reference):
    """Return clauses that add work the cited title does not cover, and whether unnamed work is mentioned."""
    text = " ".join(description.lower().split())
    covered = _named(WORK_KINDS, title.lower())
    if not covered & _named(WORK_KINDS, text):
        return [], False
    separate, unnamed = [], False
    for clause in CLAUSE_BREAK.split(text):
        # A new panel goes beyond the request even when it serves the covered work.
        new_panel = "power" not in covered and INSTALLED_PANEL.search(clause)
        serves = _named(WORK_KINDS, clause) & covered or SERVES_COVERED_WORK.search(clause)
        if serves and not new_panel:
            continue
        item = _added_item(clause)
        if item and not (FEED.fullmatch(item) and "power" in covered):
            separate.append(clause.strip())
        # "Extra work per CO-201" means the cited request itself.
        elif UNNAMED_WORK.search(clause) and reference.lower() not in clause:
            unnamed = True
    return separate, unnamed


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

        # A rejected or void request is already flagged, so only a live one is checked for a conflict.
        conflicts = [
            order for order in matches
            if reference is not None and order["status"] not in INACTIVE_STATUSES
            and _clearly_different_work(ticket["description"], order["title"])
        ]
        # The number may be right, but a note that names no work gives nothing to check it against.
        unverified = [
            order for order in matches
            if reference is not None and order["status"] not in INACTIVE_STATUSES
            and _names_no_work(ticket["description"], reference)
        ]
        matches = [order for order in matches if order not in conflicts and order not in unverified]
        partial, uncovered = [], []
        if reference is not None and matches and matches[0]["status"] not in INACTIVE_STATUSES:
            uncovered, unnamed = _beyond_request(ticket["description"], matches[0]["title"], reference)
            if uncovered or unnamed:
                partial, matches = matches, []

        reasons = []
        if conflicts:
            reasons.append("cited_change_request_covers_different_work")
        elif uncovered:
            reasons.append("work_not_covered_by_cited_change_request")
        elif reference is not None and not matches and not unverified and not partial:
            reasons.append("referenced_change_request_missing")
        # A rejected or void request does not cover the work, but any other match does.
        statuses = {order["status"] for order in matches}
        if statuses.issubset(INACTIVE_STATUSES) and not unverified and not partial:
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
            "needs_review": bool(unverified) or bool(partial and not uncovered) or (
                not reasons and not matches and not BASE_SCOPE.search(ticket["description"].lower())
            ),
            "email_matches": emails,
            "change_request_matches": [
                {
                    "change_order_id": order["change_order_id"],
                    "status": order["status"],
                    "source": order["source"],
                }
                for order in matches
            ],
            "conflicting_change_requests": [
                {
                    "change_order_id": order["change_order_id"],
                    "status": order["status"],
                    "source": order["source"],
                }
                for order in conflicts
            ],
            "unverified_change_requests": [
                {
                    "change_order_id": order["change_order_id"],
                    "status": order["status"],
                    "source": order["source"],
                }
                for order in unverified
            ],
            "partial_change_requests": [
                {
                    "change_order_id": order["change_order_id"],
                    "status": order["status"],
                    "source": order["source"],
                }
                for order in partial
            ],
            "uncovered_work": uncovered,
        })
    return decisions
