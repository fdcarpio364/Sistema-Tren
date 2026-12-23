from io import BytesIO

import segno
from django.utils import timezone
from django.utils.formats import localize
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A5, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

TINTA, RIEL, GRIS = HexColor("#12303B"), HexColor("#B92B1B"), HexColor("#52666E")


def boletos_pdf(reserva):
    """Una página A5 horizontal por boleto vigente."""
    from .models import Boleto

    salida = BytesIO()
    ancho, alto = landscape(A5)
    c = canvas.Canvas(salida, pagesize=(ancho, alto))
    c.setTitle(f"Boletos {reserva.codigo}")
    boletos = Boleto.objects.filter(pasajero__reserva=reserva).exclude(
        estado=Boleto.Estado.CANCELADO
    )
    for boleto in boletos.select_related("pasajero", "viaje__ruta__origen", "viaje__ruta__destino"):
        _pagina(c, boleto, reserva, ancho, alto)
        c.showPage()
    c.save()
    return salida.getvalue()


def _pagina(c, boleto, reserva, ancho, alto):
    margen = 12 * mm
    ruta = boleto.viaje.ruta
    c.setFillColor(TINTA)
    c.rect(0, alto - 24 * mm, ancho, 24 * mm, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(margen, alto - 15 * mm, "Tren de la Libertad")
    c.setFont("Helvetica", 10)
    c.drawRightString(ancho - margen, alto - 15 * mm, f"Reserva {reserva.codigo}")

    # Código QR: contiene solo el identificador UUID del boleto.
    lado = 58 * mm
    imagen = BytesIO()
    segno.make(str(boleto.codigo), error="m", micro=False).save(imagen, kind="png", scale=10, border=2)
    imagen.seek(0)
    x_qr = ancho - margen - lado
    y_qr = alto - 34 * mm - lado
    c.drawImage(ImageReader(imagen), x_qr, y_qr, lado, lado)
    c.setFillColor(TINTA)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(x_qr + lado / 2, y_qr - 7 * mm, boleto.codigo_legible)
    c.setFont("Helvetica", 8)
    c.setFillColor(GRIS)
    c.drawCentredString(x_qr + lado / 2, y_qr - 12 * mm, "Código manual")

    limite = x_qr - margen - 6 * mm
    y = alto - 38 * mm
    c.setFillColor(RIEL)
    for linea in simpleSplit(
        f"{ruta.origen.ciudad} – {ruta.destino.ciudad}", "Helvetica-Bold", 20, limite
    ):
        c.setFont("Helvetica-Bold", 20)
        c.drawString(margen, y, linea)
        y -= 8 * mm
    y -= 3 * mm
    local = timezone.localtime(boleto.viaje.salida)
    datos = [
        ("Pasajero", boleto.pasajero.nombre_completo),
        ("Documento", boleto.pasajero.documento_oculto.replace("•", "*")),
        ("Fecha y hora de salida", f"{local:%d/%m/%Y}  {local:%H:%M}"),
        ("Estación de salida", ruta.origen.nombre),
        ("Tarifa", f"{boleto.pasajero.get_tipo_display()}  ${localize(boleto.precio)}"),
    ]
    for etiqueta, valor in datos:
        c.setFillColor(GRIS)
        c.setFont("Helvetica", 8)
        c.drawString(margen, y, etiqueta)
        y -= 5 * mm
        c.setFillColor(TINTA)
        c.setFont("Helvetica-Bold", 12)
        for linea in simpleSplit(str(valor), "Helvetica-Bold", 12, limite)[:2]:
            c.drawString(margen, y, linea)
            y -= 5 * mm
        y -= 2.5 * mm

    c.setFillColor(GRIS)
    c.setFont("Helvetica", 8)
    c.drawString(
        margen, 9 * mm, "Presenta este código y tu documento. Válido solo para este viaje, una vez."
    )
