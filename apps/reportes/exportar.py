"""Un exportador por formato. Todos reciben el reporte y los mismos indicadores."""

from io import BytesIO
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TITULO = "Reporte del servicio - Tren de la Libertad"


def _alcance(reporte):
    return (
        f"Salidas del {reporte.fecha_inicio:%d/%m/%Y} al {reporte.fecha_fin:%d/%m/%Y}. "
        f"Recorrido: {reporte.ruta or 'todos'}."
    )


def a_pdf(reporte, datos):
    salida, estilos = BytesIO(), getSampleStyleSheet()
    normal = estilos["BodyText"]
    partes = [Paragraph(TITULO, estilos["Title"]), Paragraph(escape(_alcance(reporte)), normal)]
    for titulo, filas in [("Resumen", datos.resumen()), *datos.grupos()]:
        if not filas:
            continue
        partes += [Spacer(1, 12), Paragraph(titulo, estilos["Heading2"])]
        # Párrafos en las celdas: un texto largo pasa a otra línea en vez de salirse.
        tabla = Table(
            [[Paragraph(escape(str(n)), normal), str(v)] for n, v in filas], colWidths=[340, 110]
        )
        tabla.setStyle(
            TableStyle(
                [
                    ("LINEBELOW", (0, 0), (-1, -1), 0.5, HexColor("#CFDAD9")),
                    ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        partes.append(tabla)
    SimpleDocTemplate(salida, pagesize=A4, title=TITULO).build(partes)
    return salida.getvalue()


def _celda(hoja, fila, columna, valor, **estilo):
    celda = hoja.cell(fila, columna, valor)
    if isinstance(valor, str):
        # Un texto escrito por un usuario que empiece con «=» no debe ejecutarse como fórmula.
        celda.data_type = "s"
    for atributo, contenido in estilo.items():
        setattr(celda, atributo, contenido)


def a_excel(reporte, datos):
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Resumen"
    _celda(hoja, 1, 1, TITULO, font=Font(bold=True, size=14))
    _celda(hoja, 2, 1, _alcance(reporte))
    for i, (nombre, valor) in enumerate(datos.resumen(), start=4):
        _celda(hoja, i, 1, nombre)
        _celda(hoja, i, 2, valor)
    hoja.column_dimensions["A"].width = 42
    hoja.column_dimensions["B"].width = 14
    for titulo, filas in datos.grupos():
        otra = libro.create_sheet(titulo)
        _celda(otra, 1, 1, titulo.removeprefix("Por ").capitalize(), font=Font(bold=True))
        _celda(otra, 1, 2, "Boletos", font=Font(bold=True))
        for i, (nombre, valor) in enumerate(filas, start=2):
            _celda(otra, i, 1, nombre)
            _celda(otra, i, 2, valor)
        otra.column_dimensions["A"].width = 42
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def a_xml(reporte, datos):
    raiz = ET.Element(
        "reporte",
        desde=reporte.fecha_inicio.isoformat(),
        hasta=reporte.fecha_fin.isoformat(),
        recorrido=str(reporte.ruta or "todos"),
    )
    for titulo, filas in [("Resumen", datos.resumen()), *datos.grupos()]:
        grupo = ET.SubElement(raiz, "grupo", nombre=titulo)
        for nombre, valor in filas:
            ET.SubElement(grupo, "indicador", nombre=str(nombre)).text = str(valor)
    ET.indent(raiz)
    return ET.tostring(raiz, encoding="utf-8", xml_declaration=True)


EXPORTADORES = {
    "pdf": (a_pdf, "application/pdf"),
    "xlsx": (a_excel, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "xml": (a_xml, "application/xml"),
}
