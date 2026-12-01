"""Field-level precision, recall and F1 for person records.

Rules (docs/ANNOTATION_GUIDE.md):

- A record is a person with a stated birth or death. Predicted records with no
  birth or death field are not records; they are dropped and counted, the same
  way for every extractor.
- Predicted records are paired with ground-truth records by name similarity
  (greedy, best pair first, each record used once).
- Then each field is scored: a correct value is a true positive; a wrong value is
  both a false positive and a false negative; a value with no counterpart is a
  false positive (predicted) or false negative (ground truth).
- Dates must match exactly, precision and `~` included. Names and places match
  after normalization (historical letterforms, case, surrounding punctuation),
  either exactly or, in the fuzzy variant, above a similarity threshold.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from rapidfuzz import fuzz

from docintel.eval.cer import normalize
from docintel.schema import PartialDate, PersonRecord

FIELDS = ("name", "birth_date", "birth_place", "death_date", "death_place")
EVENT_FIELDS = FIELDS[1:]
PAIRING_THRESHOLD = 0.7
FUZZY_THRESHOLD = 0.9


def has_event(record: PersonRecord) -> bool:
    return any(getattr(record, f) is not None for f in EVENT_FIELDS)


def norm_text(value: str) -> str:
    return normalize(value, "normalized").casefold().strip(" ,.;:")


def similarity(a: str, b: str) -> float:
    return fuzz.ratio(norm_text(a), norm_text(b)) / 100


def same_value(
    field: str,
    predicted: str | PartialDate | None,
    gold: str | PartialDate | None,
    fuzzy: float | None,
) -> bool:
    if predicted is None or gold is None:
        return False
    if isinstance(predicted, PartialDate) or isinstance(gold, PartialDate):
        return predicted == gold
    if norm_text(predicted) == norm_text(gold):
        return True
    return fuzzy is not None and similarity(predicted, gold) >= fuzzy


def pair_records(
    predicted: list[PersonRecord], gold: list[PersonRecord], threshold: float = PAIRING_THRESHOLD
) -> list[tuple[int, int]]:
    """Greedy one-to-one pairing by name similarity, best first."""
    candidates = sorted(
        (
            (similarity(p.name, g.name), i, j)
            for i, p in enumerate(predicted)
            for j, g in enumerate(gold)
        ),
        key=lambda c: (-c[0], c[1], c[2]),  # best first; ties go to the earlier record
    )
    used_p: set[int] = set()
    used_g: set[int] = set()
    pairs = []
    for score, i, j in candidates:
        if score < threshold:
            break
        if i not in used_p and j not in used_g:
            pairs.append((i, j))
            used_p.add(i)
            used_g.add(j)
    return sorted(pairs)


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def __iadd__(self, other: Counts) -> Counts:
        self.tp += other.tp
        self.fp += other.fp
        self.fn += other.fn
        return self

    @property
    def precision(self) -> float | None:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None

    @property
    def f1(self) -> float | None:
        p, r = self.precision, self.recall
        if p is None or r is None or p + r == 0:
            return None if p is None or r is None else 0.0
        return 2 * p * r / (p + r)


@dataclass
class FieldScores:
    by_field: dict[str, Counts]
    dropped_without_event: int = 0

    @property
    def overall(self) -> Counts:
        total = Counts()
        for counts in self.by_field.values():
            total += counts
        return total

    def __iadd__(self, other: FieldScores) -> FieldScores:
        for field in FIELDS:
            self.by_field[field] += other.by_field[field]
        self.dropped_without_event += other.dropped_without_event
        return self


def empty_scores() -> FieldScores:
    return FieldScores(by_field={f: Counts() for f in FIELDS})


def score_page(
    predicted: list[PersonRecord], gold: list[PersonRecord], fuzzy: float | None = None
) -> FieldScores:
    kept = [r for r in predicted if has_event(r)]
    scores = empty_scores()
    scores.dropped_without_event = len(predicted) - len(kept)
    pairs = pair_records(kept, gold)
    paired_p = {i for i, _ in pairs}
    paired_g = {j for _, j in pairs}
    for field in FIELDS:
        counts = scores.by_field[field]
        for i, j in pairs:
            p, g = getattr(kept[i], field), getattr(gold[j], field)
            if same_value(field, p, g, fuzzy):
                counts.tp += 1
                continue
            counts.fp += p is not None
            counts.fn += g is not None
        counts.fp += sum(
            getattr(r, field) is not None for i, r in enumerate(kept) if i not in paired_p
        )
        counts.fn += sum(
            getattr(r, field) is not None for j, r in enumerate(gold) if j not in paired_g
        )
    return scores


def score_pages(
    pages: Iterable[tuple[list[PersonRecord], list[PersonRecord]]], fuzzy: float | None = None
) -> FieldScores:
    total = empty_scores()
    for predicted, gold in pages:
        total += score_page(predicted, gold, fuzzy)
    return total
