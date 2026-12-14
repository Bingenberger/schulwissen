from django import template

from nextcloud import client

register = template.Library()


@register.simple_tag(takes_context=True)
def nextcloud_link(context, pfad: str) -> str:
    """Adresse der Datei in der Nextcloud; ohne Zugang bleibt der Link leer statt zu stürzen.

    Die Adresse der Nextcloud wird je Vorlage nur einmal gelesen, nicht je Datei.
    """
    speicher = context.render_context
    if "nextcloud_basis" not in speicher:
        try:
            speicher["nextcloud_basis"] = client.weblink_basis()
        except client.NextcloudFehler:
            speicher["nextcloud_basis"] = ""
    basis = speicher["nextcloud_basis"]
    return client.weblink(pfad, basis) if basis else ""
