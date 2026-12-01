import pytest

from docintel.eval.cer import cer, corpus_cer, edit_counts, normalize

LONG_S = "\N{LATIN SMALL LETTER LONG S}"
COMBINING_E = "\N{COMBINING LATIN SMALL LETTER E}"
DOUBLE_HYPHEN = "\N{DOUBLE OBLIQUE HYPHEN}"


def test_identical_text_has_zero_cer() -> None:
    assert cer("Johann Sebastian", "Johann Sebastian") == 0.0


def test_one_substitution() -> None:
    # 1 edit over 10 reference characters
    assert cer("Leipzig 17", "Leipzig 1?") == pytest.approx(0.1)


def test_cer_can_exceed_one_when_hypothesis_is_much_longer() -> None:
    assert cer("ab", "abcdef") == pytest.approx(2.0)


def test_layout_whitespace_is_not_an_error() -> None:
    assert cer("geboren zu\nLeipzig", "geboren  zu Leipzig ") == 0.0


def test_raw_level_counts_long_s_as_an_error() -> None:
    assert cer(f"Hau{LONG_S}", "Haus", level="raw") == pytest.approx(0.25)


def test_normalized_level_maps_historical_letterforms() -> None:
    assert normalize(f"Hau{LONG_S}", "normalized") == "Haus"
    assert normalize(f"Mu{COMBINING_E}nchen", "normalized") == "München"
    assert cer(f"Hau{LONG_S} in Mu{COMBINING_E}nchen", "Haus in München", "normalized") == 0.0


@pytest.mark.parametrize("hyphen", ["-", DOUBLE_HYPHEN])
def test_normalized_level_joins_line_end_hyphenation(hyphen: str) -> None:
    assert normalize(f"Bürger{hyphen}\n  meister", "normalized") == "Bürgermeister"
    # A hyphen inside a line is real and stays.
    assert normalize("Nord- und Süddeutschland", "normalized") == "Nord- und Süddeutschland"


def test_nfc_makes_composed_and_decomposed_umlauts_equal() -> None:
    decomposed = "Mu\N{COMBINING DIAERESIS}nchen"
    assert cer("München", decomposed) == 0.0


def test_empty_reference_is_an_error() -> None:
    with pytest.raises(ValueError):
        cer("   ", "text")


def test_corpus_cer_weights_by_reference_length() -> None:
    pairs = [("abcdefghij", "abcdefghij"), ("ab", "xx")]  # 0 of 10, 2 of 2
    assert corpus_cer(pairs) == pytest.approx(2 / 12)
    assert edit_counts("ab", "xx") == (2, 2)


def test_corpus_cer_with_no_reference_text_is_an_error() -> None:
    with pytest.raises(ValueError):
        corpus_cer([("", "")])


def test_ocr_rendering_of_the_fraktur_hyphen_joins_words() -> None:
    assert normalize("Bürger=\nmeister", "normalized") == "Bürgermeister"
    # Only after a letter: an equals sign in a formula-like line stays.
    assert normalize("a = \nb", "normalized") == "a = b"


@pytest.mark.parametrize("dash", ["\N{EM DASH}", "--", "\N{EN DASH}"])
def test_long_dashes_are_written_one_way(dash: str) -> None:
    assert normalize(f"1650{dash}52", "normalized") == "1650\N{EN DASH}52"
    assert normalize(f"1650{dash}52", "raw") == f"1650{dash}52"
