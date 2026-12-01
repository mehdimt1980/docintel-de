"""Turn a Wikisource ADB article into plain text, split by printed page.

German Wikisource transcribes each ADB article as running text with
`{{Seite|N}}` where printed page N begins. Its conventions: long s is written
as s, words hyphenated across lines are joined, line breaks are not kept,
author signatures are `{{ADBAutor|...}}`, and later corrections live in
`<ref>` notes that are not part of the printed page.

The converter is strict: markup it does not know is not guessed at. It leaves
a marker in the text, and any page containing one is excluded from the data
set (see `has_unsupported`).
"""

from __future__ import annotations

import re

import mwparserfromhell
from mwparserfromhell.nodes import (
    Comment,
    Heading,
    HTMLEntity,
    Node,
    Tag,
    Template,
    Text,
    Wikilink,
)
from mwparserfromhell.wikicode import Wikicode

_PAGE = "\x00"  # surrounds a page number in rendered text
_UNSUPPORTED = "\x01"  # surrounds the name of markup we do not convert

# Templates that print nothing on the page.
_SILENT_TEMPLATES = {"ADBDaten", "Anker", "References", "references"}
# Tags whose contents are printed text (formatting only).
_TRANSPARENT_TAGS = {"b", "i", "tt"}
# Tags that are editorial or structural and print nothing.
_SILENT_TAGS = {"ref", "references", "dd", "dl"}


def _unsupported(name: str) -> str:
    return f"{_UNSUPPORTED}{name}{_UNSUPPORTED}"


def _render(code: Wikicode | None) -> str:
    if code is None:
        return ""
    return "".join(_render_node(node) for node in code.nodes)


def _template_name(node: Template) -> str:
    return str(node.name.strip_code()).strip()


def _render_node(node: Node) -> str:
    if isinstance(node, Text):
        return str(node.value)
    if isinstance(node, HTMLEntity):
        return str(node.normalize())
    if isinstance(node, Comment):
        return ""
    if isinstance(node, Wikilink):
        return _render(node.text if node.text is not None else node.title)
    if isinstance(node, Template):
        name = _template_name(node)
        if name == "Seite" and node.has(1):
            return f"{_PAGE}{str(node.get(1).value.strip_code()).strip()}{_PAGE}"
        if name == "ADBAutor" and node.has(1):
            return _render(node.get(1).value)
        if name in _SILENT_TEMPLATES:
            return ""
        return _unsupported(f"template:{name}")
    if isinstance(node, Tag):
        tag = str(node.tag).strip().lower()
        if tag in _TRANSPARENT_TAGS:
            return _render(node.contents)
        if tag in _SILENT_TAGS:
            return ""
        if tag == "br":
            return "\n"
        return _unsupported(f"tag:{tag}")
    return _unsupported(f"node:{type(node).__name__}")


def _body(code: Wikicode) -> Wikicode:
    """The article up to its first heading; ADB headings only start editorial appendices."""
    nodes = code.nodes
    for i, node in enumerate(nodes):
        if isinstance(node, Heading):
            return mwparserfromhell.wikicode.Wikicode(nodes[:i])
    return code


def _tidy(text: str) -> str:
    lines = (re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def split_by_page(wikitext: str, start_page: int) -> dict[int, str]:
    """Plain text of one article, keyed by the printed page it appears on."""
    rendered = _render(_body(mwparserfromhell.parse(wikitext)))
    parts = rendered.split(_PAGE)
    pages: dict[int, str] = {start_page: _tidy(parts[0])}
    for number, text in zip(parts[1::2], parts[2::2], strict=True):
        if not number.isdigit():
            raise ValueError(f"page marker without a number: {number!r}")
        pages[int(number)] = _tidy(text)
    return pages


def has_unsupported(text: str) -> bool:
    """True if the text contains markup the converter did not handle."""
    return _UNSUPPORTED in text


def unsupported_names(text: str) -> list[str]:
    return text.split(_UNSUPPORTED)[1::2]
