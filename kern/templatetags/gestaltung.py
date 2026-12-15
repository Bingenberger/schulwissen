"""Hilfen für das Seitengerüst (basis.html)."""

from __future__ import annotations

from django import template

register = template.Library()


class _MerkeNode(template.Node):
    def __init__(self, nodelist: template.NodeList, name: str) -> None:
        self.nodelist = nodelist  # child_nodelists: Blöcke darin bleiben überschreibbar
        self.name = name

    def render(self, context: template.Context) -> str:
        context[self.name] = self.nodelist.render(context).strip()
        return ""


@register.tag
def merke(parser: template.base.Parser, token: template.base.Token) -> _MerkeNode:
    """``{% merke name %}…{% endmerke %}`` legt den gerenderten Inhalt (ohne
    Leerraum am Rand) als Variable ``name`` ab, statt ihn auszugeben.

    basis.html merkt sich so den Wert des Blocks ``form`` („rand“ oder „breit“),
    denn Django kann einen Block nicht zweimal verwenden oder auf Inhalt prüfen.
    """
    teile = token.split_contents()
    if len(teile) != 2:
        raise template.TemplateSyntaxError("merke braucht genau einen Namen: {% merke name %}")
    nodelist = parser.parse(("endmerke",))
    parser.delete_first_token()
    return _MerkeNode(nodelist, teile[1])
