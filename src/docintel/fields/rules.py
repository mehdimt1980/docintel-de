"""Path A, step 2: rule-based person records from ADB page text.

ADB entries follow a house style: each opens with "Lemma: Given names X., ...",
then states birth and death in a few set phrases ("geb. am 14. Juni 1726 zu
Langenau", "† 1249", "starb zu Dorpat 1788"). The rules read that style and
nothing else:

- They find each biography that starts on the page and take the subject's name
  as printed (the text between the colon and the first comma).
- They look for the subject's first birth and first death phrase in the entry.
- Text before the first heading continues a biography from the previous page; its
  subject is not named on this page, so it is skipped.
- Births and deaths of other people (a father's "gest. am ...") are not attempted.

Known limits are deliberate: the rules are a transparent baseline, not a
reimplementation of a model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from docintel.eval.cer import modernize
from docintel.schema import PartialDate, PersonRecord

_MONTHS = {
    "januar": 1, "jan": 1, "februar": 2, "febr": 2, "feb": 2, "märz": 3, "marz": 3,
    "april": 4, "apr": 4, "mai": 5, "juni": 6, "juli": 7, "august": 8, "aug": 8,
    "september": 9, "septbr": 9, "sept": 9, "sep": 9, "october": 10, "octbr": 10,
    "oct": 10, "oktober": 10, "okt": 10, "november": 11, "novbr": 11, "nov": 11,
    "december": 12, "decbr": 12, "dec": 12, "dezember": 12, "dez": 12,
}  # fmt: skip
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
DATE = (
    rf"(?:(?P<{{p}}circa>um|ca\.|etwa)\s+)?"
    rf"(?:(?:(?P<{{p}}day>\d{{{{1,2}}}})\.\s*)?(?P<{{p}}month>(?i:{_MONTH}))\.?\s+)?"
    rf"(?P<{{p}}year>\d{{{{3,4}}}})(?!\d)"
)
_APOSTROPHES = "'\N{RIGHT SINGLE QUOTATION MARK}"
PLACE = r"(?P<{p}place>[A-ZÄÖÜ][\wäöüß" + _APOSTROPHES + r"-]+)"
ON = r"(?:am|den)\s+"
AT = r"(?:zu|in)\s+"


def _date(p: str) -> str:
    return DATE.format(p=p)


def _place(p: str) -> str:
    return PLACE.format(p=p)


_BIRTH = [
    # geb. am 14. Juni 1726 zu Langenau
    rf"(?:geb\.|geboren)\s+(?:{ON})?{_date('d_')}(?:,?\s+{AT}{_place('p_')})?",
    # geboren zu Altenfähren auf Rügen 1719 / geboren zu Mühlhausen ... am 27. Dec. 1774
    rf"geboren\s+{AT}{_place('p_')}[^.;]{{0,60}}?\s(?:{ON})?{_date('d_')}",
]
# Place only, no date: "aus Trier gebürtig", "gebürtig aus Trier" (a native of Trier).
_BIRTH_PLACE_ONLY = [
    rf"aus\s+{_place('p_')}\s+gebürtig",
    rf"gebürtig\s+(?:aus|von)\s+{_place('p_')}",
]
_DEATH = [
    # † am 2. Sept. 1800 zu Gotha / gest. 1249
    rf"(?:†|gest\.|gestorben)\s*(?:{ON})?{_date('d_')}(?:,?\s+{AT}{_place('p_')})?",
    # starb zu Dorpat 1788
    rf"starb\s+{AT}{_place('p_')}\s+(?:{ON})?{_date('d_')}",
    # am 14. Septbr. 1669 zu Trier starb
    rf"{ON}{_date('d_')}\s+{AT}{_place('p_')}\s+(?:starb|gestorben)",
    # am 18. Mai 1823 gestorben ist
    rf"{ON}{_date('d_')}\s+(?:starb|gestorben)",
]
_BIRTH_RE = [re.compile(p) for p in _BIRTH]
_BIRTH_PLACE_RE = [re.compile(p) for p in _BIRTH_PLACE_ONLY]
_DEATH_RE = [re.compile(p) for p in _DEATH]

# "Geißler: Johann Gottfried G., ..." at the start of a line.
_HEADING = re.compile(
    r"(?P<lemma>[A-ZÄÖÜ][\wäöüß" + _APOSTROPHES + r"-]+(?: \([^)]{1,60}\))?):\s+"
    r"(?P<name>[^,:;]{2,60}?),"
)
# A heading follows a line that ends a sentence (an author's signature, "Beck.") or the
# running header's page number, or sits in the first lines of the page.
_ENDS_ENTRY = re.compile(r"[.!?\d]\s*$")
_TOP_LINES = 2


@dataclass(frozen=True)
class Event:
    date: PartialDate | None
    place: str | None
    evidence: str


def _parse_date(m: re.Match[str], prefix: str) -> PartialDate | None:
    groups = m.groupdict()
    year = groups.get(f"{prefix}year")
    if year is None:
        return None
    month_name = groups.get(f"{prefix}month")
    month = _MONTHS[month_name.lower()] if month_name else None
    day_text = groups.get(f"{prefix}day")
    day = int(day_text) if day_text and month else None
    try:
        return PartialDate(
            year=int(year), month=month, day=day, approximate=bool(groups.get(f"{prefix}circa"))
        )
    except ValueError:
        return None


def _first_event(
    patterns: list[re.Pattern[str]],
    text: str,
    place_only: list[re.Pattern[str]] | None = None,
) -> Event | None:
    """The entry's first event phrase. A place-only phrase ("aus Trier gebürtig") supplies the
    place when the first dated phrase has none, or stands alone when there is no dated one."""
    found = [m for p in patterns if (m := p.search(text))]
    first = min(found, key=lambda m: m.start()) if found else None
    places = [m for p in place_only or [] if (m := p.search(text))]
    first_place = min(places, key=lambda m: m.start()) if places else None
    if first is None and first_place is None:
        return None
    date = _parse_date(first, "d_") if first else None
    place = first.groupdict().get("p_place") if first else None
    evidence = [first.group(0)] if first else []
    if place is None and first_place is not None:
        place = first_place.group("p_place")
        evidence.append(first_place.group(0))
    return Event(date=date, place=place, evidence="; ".join(evidence))


def prepare(text: str) -> list[str]:
    """Non-empty lines, with line-end hyphenation joined, long s as s, spaces collapsed."""
    lines = (" ".join(line.split()) for line in modernize(text).split("\n"))
    return [line for line in lines if line]


def _entries(lines: list[str]) -> list[tuple[re.Match[str], str]]:
    """Each biography heading on the page with the text of its entry, as one line."""
    starts = []
    for i, line in enumerate(lines):
        m = _HEADING.match(line)
        if m and (i < _TOP_LINES or _ENDS_ENTRY.search(lines[i - 1])):
            starts.append((i, m))
    entries = []
    for k, (i, m) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        body = " ".join([lines[i][m.end() :], *lines[i + 1 : end]])
        entries.append((m, body))
    return entries


def extract_records(text: str) -> list[PersonRecord]:
    """Person records for the biographies that start in this page text."""
    records = []
    for heading, entry in _entries(prepare(text)):
        birth = _first_event(_BIRTH_RE, entry, _BIRTH_PLACE_RE)
        death = _first_event(_DEATH_RE, entry)
        if birth is None and death is None:
            continue
        evidence = "; ".join(e.evidence for e in (birth, death) if e is not None)
        records.append(
            PersonRecord(
                name=heading.group("name").strip(),
                birth_date=birth.date if birth else None,
                birth_place=birth.place if birth else None,
                death_date=death.date if death else None,
                death_place=death.place if death else None,
                evidence=evidence,
            )
        )
    return records
