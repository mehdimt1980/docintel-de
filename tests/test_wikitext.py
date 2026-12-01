from docintel.data.wikitext import has_unsupported, split_by_page, unsupported_names

# Shaped like a real ADB article on German Wikisource (text shortened).
ARTICLE = """{{ADBDaten
|TITEL=Fulda, Friedrich Karl von
|BAND=8
|ANFANGSSEITE=192
|ENDSEITE=193
|BEARBEITUNGSSTAND=fertig
}}
'''Fulda:''' ''Friedrich Karl'' von F., Sohn des [[ADB:Fulda, Friedrich Karl|Vorigen]],
war geboren zu Mühlhausen<ref name="ZuB-1"/> am 27. Dec. 1774, unter [[ADB:Spittler, L.|Spittler]],
{{Seite|193}} und [[ADB:Sartorius, Georg|Sartorius]] mit <tt>„De lichenum“</tt> &amp; mehr.

:[[ADB:Zahn, J. C.|J. C. Zahn]], Ulfilas, Leipzig 1805.

{{ADBAutor|Inama.}}

== [Zusätze und Berichtigungen] ==
<references>
<ref name="ZuB-1">Z. 3 v. o.: Mühlhausen a. d. Enz.</ref>
</references>
"""


def test_article_is_split_at_page_markers() -> None:
    pages = split_by_page(ARTICLE, start_page=192)
    assert sorted(pages) == [192, 193]
    assert pages[192] == (
        "Fulda: Friedrich Karl von F., Sohn des Vorigen,\n"
        "war geboren zu Mühlhausen am 27. Dec. 1774, unter Spittler,"
    )
    assert pages[193] == (
        "und Sartorius mit „De lichenum“ & mehr.\nJ. C. Zahn, Ulfilas, Leipzig 1805.\nInama."
    )


def test_editorial_corrections_are_not_page_text() -> None:
    text = "\n".join(split_by_page(ARTICLE, start_page=192).values())
    assert "Enz" not in text
    assert "Zusätze" not in text
    assert "ANFANGSSEITE" not in text


def test_page_break_inside_italics_is_handled() -> None:
    pages = split_by_page("''Friedrich {{Seite|5}} Karl''", start_page=4)
    assert pages == {4: "Friedrich", 5: "Karl"}


def test_unknown_markup_is_flagged_not_guessed() -> None:
    pages = split_by_page("Text {{Polytonisch|λόγος}} und <math>x^2</math>.", start_page=1)
    assert has_unsupported(pages[1])
    assert unsupported_names(pages[1]) == ["template:Polytonisch", "tag:math"]


def test_known_markup_is_not_flagged() -> None:
    pages = split_by_page(ARTICLE, start_page=192)
    assert not any(has_unsupported(text) for text in pages.values())
