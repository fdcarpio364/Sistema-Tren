import segno
from django import template
from django.utils.safestring import mark_safe

register = template.Library()


@register.simple_tag
def qr(texto):
    """Dibuja el código QR como SVG dentro de la página."""
    codigo = segno.make(str(texto), error="m", micro=False)
    return mark_safe(  # noqa: S308 - lo genera segno a partir de un UUID
        codigo.svg_inline(scale=5, border=3, dark="#12303b", light="#ffffff", omitsize=True)
    )


@register.inclusion_tag("_estado.html")
def estado(clave, texto):
    return {"clave": clave, "texto": texto}
