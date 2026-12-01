"""Character error rate (CER) at two normalization levels.

- ``raw``: Unicode NFC and whitespace collapsed to single spaces. Line breaks and
  indentation are layout, not reading errors, so they are not counted.
- ``normalized``: additionally maps historical letterforms to modern ones (long s,
  r rotunda, superscript-e umlauts), joins words hyphenated across lines, and
  writes every long dash the same way. This separates "read the glyph wrongly"
  from "chose a different transcription convention".

The Fraktur hyphen is a double oblique stroke. OCR engines write it as ``=`` or
U+2E17, transcriptions as ``-``; at a line end all three join the word. Long
dashes appear as em dash, en dash or ``--`` depending on the engine; all become
an en dash, the Wikisource convention.

CER = Levenshtein distance / reference length, counted in Unicode code points
after NFC. The corpus figure sums distances and lengths over pages, so long pages
weigh more than short ones.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from typing import Literal

from rapidfuzz.distance import Levenshtein

Level = Literal["raw", "normalized"]

_COMBINING_E = "\N{COMBINING LATIN SMALL LETTER E}"
_LETTER_MAP = {
    "\N{LATIN SMALL LETTER LONG S}": "s",
    "\N{LATIN SMALL LETTER R ROTUNDA}": "r",
    f"a{_COMBINING_E}": "ä",
    f"o{_COMBINING_E}": "ö",
    f"u{_COMBINING_E}": "ü",
    f"A{_COMBINING_E}": "Ä",
    f"O{_COMBINING_E}": "Ö",
    f"U{_COMBINING_E}": "Ü",
}
# A hyphen at a line end, after a letter, joins the word: ASCII "-", the Fraktur double
# oblique hyphen, or "=" (how OCR engines commonly render that glyph).
_LINE_HYPHEN = re.compile("(?<=\\w)[-=\N{DOUBLE OBLIQUE HYPHEN}][ \t]*\n\\s*")
_LONG_DASH = re.compile("\N{EM DASH}|(?<!-)--(?!-)")
_EN_DASH = "\N{EN DASH}"
_WHITESPACE = re.compile(r"\s+")


def modernize(text: str) -> str:
    """The normalized-level changes, keeping line breaks: hyphenated words joined, one kind of
    long dash, modern letterforms, NFC."""
    text = _LINE_HYPHEN.sub("", text)
    text = _LONG_DASH.sub(_EN_DASH, text)
    for old, new in _LETTER_MAP.items():
        text = text.replace(old, new)
    return unicodedata.normalize("NFC", text)


def normalize(text: str, level: Level = "raw") -> str:
    """Prepare text for comparison at the given level."""
    text = modernize(text) if level == "normalized" else unicodedata.normalize("NFC", text)
    return _WHITESPACE.sub(" ", text).strip()


def edit_counts(reference: str, hypothesis: str, level: Level = "raw") -> tuple[int, int]:
    """Return (edit distance, reference length) after normalization."""
    ref = normalize(reference, level)
    hyp = normalize(hypothesis, level)
    return Levenshtein.distance(ref, hyp), len(ref)


def cer(reference: str, hypothesis: str, level: Level = "raw") -> float:
    """CER of one page. Raises on an empty reference, where CER is undefined."""
    distance, length = edit_counts(reference, hypothesis, level)
    if length == 0:
        raise ValueError("reference is empty after normalization; CER is undefined")
    return distance / length


def corpus_cer(pairs: Iterable[tuple[str, str]], level: Level = "raw") -> float:
    """CER over many (reference, hypothesis) pairs: total edits / total reference length."""
    total_distance = 0
    total_length = 0
    for reference, hypothesis in pairs:
        distance, length = edit_counts(reference, hypothesis, level)
        total_distance += distance
        total_length += length
    if total_length == 0:
        raise ValueError("all references are empty; CER is undefined")
    return total_distance / total_length
