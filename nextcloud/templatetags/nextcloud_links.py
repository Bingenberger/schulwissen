from django import template

from nextcloud import client

register = template.Library()


@register.simple_tag
def nextcloud_link(pfad: str) -> str:
    """Adresse der Datei in der Nextcloud; ohne Zugang bleibt der Link leer statt zu stürzen."""
    try:
        return client.weblink(pfad)
    except client.NextcloudFehler:
        return ""
