"""HTML-Bereinigung für Seiteninhalte (auch Eingefügtes aus Word)."""

from __future__ import annotations

import html as _html

import nh3

ERLAUBTE_TAGS = {
    "p", "h2", "h3", "h4", "ul", "ol", "li", "strong", "em", "u", "s", "a", "blockquote",
    "table", "thead", "tbody", "tr", "th", "td", "br", "hr", "code", "pre",
}  # fmt: skip
ERLAUBTE_ATTRIBUTE = {"a": {"href"}, "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}
ERLAUBTE_SCHEMATA = {"http", "https", "mailto"}


def html_bereinigen(html: str) -> str:
    return nh3.clean(
        html or "",
        tags=ERLAUBTE_TAGS,
        attributes=ERLAUBTE_ATTRIBUTE,
        url_schemes=ERLAUBTE_SCHEMATA,
        link_rel="noopener",
        strip_comments=True,
    )


def nur_text(html: str) -> str:
    """Inhalt ohne Tags, Absätze durch Leerzeichen getrennt."""
    getrennt = (html or "").replace("<", " <")
    return " ".join(_html.unescape(nh3.clean(getrennt, tags=set())).split())
