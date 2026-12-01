"""Rule-based extraction, on invented sentences in ADB house style."""

import pytest

from docintel.fields.rules import extract_records
from docintel.schema import PartialDate

LONG_S = "\N{LATIN SMALL LETTER LONG S}"


def one(text: str) -> dict[str, object]:
    (record,) = extract_records(text)
    return record.model_dump(exclude_none=True, exclude={"evidence"})


def test_heading_birth_and_death_with_places() -> None:
    text = (
        "Muster: Johann Gottlieb M., Kantor, geb. am 14. Juni 1726 zu Hainichen in der "
        "Oberlausitz, † am 2. Sept. 1800 zu Gotha, war der Sohn eines Pfarrers."
    )
    assert one(text) == {
        "name": "Johann Gottlieb M.",
        "birth_date": PartialDate(year=1726, month=6, day=14).model_dump(exclude_none=True),
        "birth_place": "Hainichen",
        "death_date": PartialDate(year=1800, month=9, day=2).model_dump(exclude_none=True),
        "death_place": "Gotha",
    }


def test_year_only_death() -> None:
    assert one("Beispiel: Konrad v. B., Herr von Wolde, † 1249, gehört zu ...") == {
        "name": "Konrad v. B.",
        "death_date": {"year": 1249, "approximate": False},
    }


def test_place_before_date_and_starb() -> None:
    r = one("Probe: Friedrich P., Forscher, wurde geboren zu Bergen 1719 und starb zu Riga 1788.")
    assert r["birth_place"] == "Bergen"
    assert r["birth_date"] == PartialDate(year=1719).model_dump(exclude_none=True)
    assert r["death_place"] == "Riga"
    assert r["death_date"] == PartialDate(year=1788).model_dump(exclude_none=True)


def test_death_phrase_after_date() -> None:
    r = one("Probe: Victor P., Jesuit, ... als welcher er am 14. Septbr. 1669 zu Trier starb.")
    assert r["death_date"] == PartialDate(year=1669, month=9, day=14).model_dump(exclude_none=True)
    assert r["death_place"] == "Trier"
    r = one("Probe: Johann P., Lehrer, ... woselbst er am 18. Mai 1823 gestorben ist.")
    assert r["death_date"] == PartialDate(year=1823, month=5, day=18).model_dump(exclude_none=True)


def test_circa_dates_are_approximate() -> None:
    r = one("Probe: Hans P., Maler, geb. um 1650 zu Ulm.")
    assert r["birth_date"] == PartialDate(year=1650, approximate=True).model_dump(exclude_none=True)


def test_ocr_text_with_long_s_and_line_end_hyphens() -> None:
    text = f"Probe: Hans P., Maler, geb. am 3. März 1805 in Winter=\nthur, † 1870 zu Ba{LONG_S}el."
    r = one(text)
    assert r["birth_place"] == "Winterthur"
    assert r["death_place"] == "Basel"


def test_several_biographies_on_one_page() -> None:
    text = (
        "schloss die vorige Biographie ab.\nBeck.\n"
        "Erster: Anna E., Dichterin, geb. am 1. Mai 1780 zu Halle. Sie schrieb Lie=\nder.\n"
        "Kny.\nZweiter: Paul Z., Arzt, † am 9. Febr. 1801 zu Jena. Er heilte viele."
    )
    names = [r.name for r in extract_records(text)]
    assert names == ["Anna E.", "Paul Z."]


def test_continuation_and_other_people_are_skipped() -> None:
    text = (
        # the first two lines continue the previous page's entry
        "Kopf. 12\nwo er am 4. Mai 1700 starb.\nBeck.\n"
        "Dritter: Karl D., Sohn des Pfarrers Johann D. (gest. am 7. Febr. 1760), "
        "geb. am 2. Jan. 1730 zu Görlitz."
    )
    (record,) = extract_records(text)
    assert record.name == "Karl D."
    # The father's death comes first in the entry; the rules attribute it to the subject.
    assert record.death_date == PartialDate(year=1760, month=2, day=7)


@pytest.mark.parametrize(
    "text",
    [
        # a floruit date is not a birth or death
        "Ohne: Max O., Buchdrucker in Hildesheim, druckte von 1650\N{EN DASH}52.",
        # at a line start, but the line before does not end an entry
        "Kopf. 12\nerste Zeile\nder Drucker unter\nFirma: Julius G. sel. Wittwe, geb. 1700.",
    ],
)
def test_no_record_without_heading_or_event(text: str) -> None:
    assert extract_records(text) == []


def test_heading_after_the_running_header() -> None:
    text = "Kopf. 209\nKopf: Jonas K., Staatsmann, geb. am 3. März 1805 in Winterthur."
    assert one(text)["birth_place"] == "Winterthur"


@pytest.mark.parametrize("phrase", ["aus Trier gebürtig", "gebürtig aus Trier"])
def test_native_of_gives_a_birthplace_without_a_date(phrase: str) -> None:
    r = one(f"Probe: Victor P., {phrase}, Jesuit, starb zu Köln 1669.")
    assert r["birth_place"] == "Trier"
    assert "birth_date" not in r
    assert r["death_place"] == "Köln"


def test_native_of_fills_the_place_of_a_dated_birth() -> None:
    r = one("Probe: Hans P., aus Ulm gebürtig, Maler, geb. 1650, † 1700.")
    assert r["birth_place"] == "Ulm"
    assert r["birth_date"] == PartialDate(year=1650).model_dump(exclude_none=True)


def test_a_dated_birth_with_a_place_keeps_its_own_place() -> None:
    r = one("Probe: Hans P., aus Ulm gebürtig, geb. 1650 zu Augsburg.")
    assert r["birth_place"] == "Augsburg"
