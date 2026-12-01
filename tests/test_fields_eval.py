import pytest

from docintel.eval.fields import (
    Counts,
    has_event,
    pair_records,
    score_page,
    score_pages,
)
from docintel.schema import PartialDate, PersonRecord

LONG_S = "\N{LATIN SMALL LETTER LONG S}"


def person(name: str, **kw: object) -> PersonRecord:
    return PersonRecord(name=name, **kw)  # type: ignore[arg-type]


GOLD = [
    person(
        "Johann Gottfried G.",
        birth_date=PartialDate(year=1726, month=6, day=14),
        birth_place="Langenau",
        death_date=PartialDate(year=1800, month=9, day=2),
        death_place="Gotha",
    ),
    person("Johann Daniel G.", death_date=PartialDate(year=1760, month=2, day=7)),
]


def test_perfect_prediction() -> None:
    scores = score_page(GOLD, GOLD)
    assert (scores.overall.tp, scores.overall.fp, scores.overall.fn) == (7, 0, 0)
    assert scores.overall.f1 == 1.0


def test_wrong_value_is_a_false_positive_and_a_false_negative() -> None:
    predicted = [GOLD[0].model_copy(update={"death_place": "Gera"}), GOLD[1]]
    counts = score_page(predicted, GOLD).by_field["death_place"]
    assert (counts.tp, counts.fp, counts.fn) == (0, 1, 1)


def test_dates_must_match_precision_and_approximation() -> None:
    approx = GOLD[0].model_copy(
        update={"birth_date": PartialDate(year=1726, month=6, day=14, approximate=True)}
    )
    year_only = GOLD[0].model_copy(update={"birth_date": PartialDate(year=1726)})
    for wrong in (approx, year_only):
        counts = score_page([wrong, GOLD[1]], GOLD).by_field["birth_date"]
        assert (counts.tp, counts.fp, counts.fn) == (0, 1, 1)


def test_names_compare_after_normalization() -> None:
    predicted = [GOLD[0].model_copy(update={"name": "johann gottfried g"}), GOLD[1]]
    assert score_page(predicted, GOLD).by_field["name"].tp == 2
    long_s = person(f"Ge{LONG_S}ner", birth_date=PartialDate(year=1700))
    assert score_page([long_s], [long_s.model_copy(update={"name": "Gesner"})]).overall.fp == 0


def test_fuzzy_matching_accepts_near_misses_only_when_asked() -> None:
    predicted = [GOLD[0].model_copy(update={"birth_place": "Langenan"}), GOLD[1]]
    assert score_page(predicted, GOLD).by_field["birth_place"].tp == 0
    assert score_page(predicted, GOLD, fuzzy=0.85).by_field["birth_place"].tp == 1


def test_name_only_predictions_are_dropped_and_counted() -> None:
    predicted = [*GOLD, person("Thibaut"), person("Zachariae")]
    scores = score_page(predicted, GOLD)
    assert scores.dropped_without_event == 2
    assert scores.overall.fp == 0
    assert not has_event(person("Thibaut"))


def test_missed_and_invented_people() -> None:
    invented = person("Erich Ramm", death_date=PartialDate(year=1667))
    scores = score_page([GOLD[0], invented], GOLD)
    assert scores.by_field["death_date"].fn == 1  # Johann Daniel's death missed
    assert scores.by_field["death_date"].fp == 1  # Ramm's invented death
    assert scores.by_field["name"].fp == 1


def test_pairing_is_one_to_one_and_respects_the_threshold() -> None:
    predicted = [person("Johann Daniel G."), person("Johann Daniel G."), person("Xaver")]
    assert pair_records(predicted, GOLD) == [(0, 1)]


def test_counts_with_nothing_to_score() -> None:
    assert Counts().precision is None
    assert Counts().f1 is None
    assert Counts(tp=0, fp=2, fn=1).f1 == 0.0


def test_score_pages_sums_counts() -> None:
    total = score_pages([(GOLD, GOLD), ([], GOLD)])
    assert (total.overall.tp, total.overall.fn) == (7, 7)
    assert total.overall.recall == pytest.approx(0.5)
