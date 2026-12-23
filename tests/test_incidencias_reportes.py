from datetime import timedelta
from io import BytesIO
from xml.etree import ElementTree as ET

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.abordaje.services import registrar_abordaje, validar
from apps.boletos.models import Boleto
from apps.incidencias.models import Incidencia
from apps.pagos.services import cobrar_efectivo
from apps.reportes.indicadores import calcular
from apps.reportes.models import Reporte
from apps.reservas.models import Pasajero
from apps.usuarios import roles

from .test_flujo import Base


class IncidenciasTest(Base, TestCase):
    def setUp(self):
        self.crear_datos()
        self.operador = self.usuario(roles.FERROVIARIO)
        self.client.force_login(self.operador)
        self.url = reverse("incidencias:crear", args=[self.viaje.pk])

    def estado_viaje(self):
        self.viaje.refresh_from_db()
        return self.viaje.estado

    def test_retraso_exige_minutos_y_actualiza_el_viaje(self):  # RF-008_04
        datos = {"tipo": "retraso", "descripcion": "Lluvia"}
        self.assertContains(self.client.post(self.url, datos), "Indica los minutos")
        self.client.post(self.url, {**datos, "minutos_retraso": 30})
        incidencia = Incidencia.objects.get()
        self.assertEqual((incidencia.reportada_por, incidencia.viaje), (self.operador, self.viaje))
        self.assertEqual(self.estado_viaje(), "retrasado")

    def test_cancelacion_impide_vender_y_abordar(self):  # RN-17
        cobrar_efectivo(self.reservar().pk, self.operador)
        codigo = str(Boleto.objects.get().codigo)
        self.client.post(self.url, {"tipo": "cancelacion", "descripcion": "Vía cerrada"})
        self.assertEqual(self.estado_viaje(), "cancelado")
        self.assertFalse(self.viaje.a_la_venta)
        self.assertIn("cancelado", validar(codigo, self.viaje).mensaje)
        self.client.post(self.url, {"tipo": "retraso", "minutos_retraso": 5, "descripcion": "x"})
        self.assertEqual(self.estado_viaje(), "cancelado")
        self.assertEqual(Incidencia.objects.count(), 1)

    def test_control_reporta_pero_no_cancela(self):  # RN-15
        self.client.force_login(self.usuario(roles.CONTROL))
        self.client.post(self.url, {"tipo": "cancelacion", "descripcion": "x"})
        self.assertEqual((self.estado_viaje(), Incidencia.objects.count()), ("programado", 0))
        self.client.post(self.url, {"tipo": "abordaje", "descripcion": "QR dañado"})
        self.assertEqual(Incidencia.objects.count(), 1)

    def test_soporte_atiende_y_resuelve(self):
        self.client.post(self.url, {"tipo": "tecnica", "descripcion": "Falla del lector"})
        url = reverse("incidencias:atender", args=[Incidencia.objects.get().pk])
        self.assertEqual(self.client.post(url, {"accion": "tomar"}).status_code, 403)
        soporte = self.usuario(roles.SOPORTE)
        self.client.force_login(soporte)
        self.client.post(url, {"accion": "tomar"})
        self.assertEqual(Incidencia.objects.get().estado, "en_atencion")
        self.client.post(url, {"accion": "resolver", "resultado": ""})
        self.assertEqual(Incidencia.objects.get().estado, "en_atencion")
        self.client.post(url, {"accion": "resolver", "resultado": "Lector cambiado"})
        final = Incidencia.objects.get()
        self.assertEqual((final.estado, final.atendida_por), ("resuelta", soporte))

    def test_viaje_avanza_en_orden(self):
        url = reverse("incidencias:avanzar", args=[self.viaje.pk])
        for esperado in ("en_curso", "finalizado", "finalizado"):
            self.client.post(url)
            self.assertEqual(self.estado_viaje(), esperado)


class ReportesTest(Base, TestCase):
    def setUp(self):
        self.crear_datos()
        operador = self.usuario(roles.BOLETERIA)
        cobrar_efectivo(self.reservar(3, operador=operador).pk, operador)
        cobrar_efectivo(self.reservar(1).pk, operador)
        self.vencer(self.reservar(2))
        registrar_abordaje(str(Boleto.objects.first().codigo), self.viaje, operador)
        self.hoy = timezone.localdate()
        self.gestor = self.usuario(roles.INSTITUCIONAL)
        self.client.force_login(self.gestor)

    def test_indicadores(self):  # RF-009
        d = calcular(self.hoy, self.hoy)
        self.assertEqual((d.boletos, d.ingresos, d.abordajes, d.ocupacion), (4, 80, 1, 40.0))
        self.assertEqual((d.porcentaje_web, d.reservas_no_concretadas), (25.0, 1))
        self.assertEqual(d.por_procedencia, [("Quito", 4)])
        self.assertEqual(d.por_tipo, [("Nacional", 4)])
        self.assertEqual([n for _, n in d.por_viaje], [4])
        vacio = calcular(self.hoy + timedelta(days=1), self.hoy + timedelta(days=2))
        self.assertEqual((vacio.boletos, vacio.ocupacion), (0, 0))

    def generar(self, formato):
        datos = {"fecha_inicio": self.hoy, "fecha_fin": self.hoy, "formato": formato}
        return self.client.post(reverse("reportes:generar"), datos, follow=True).content

    def test_tres_formatos_con_los_mismos_datos(self):
        Pasajero.objects.update(procedencia="=1+1 <b>&")
        self.assertTrue(self.generar("pdf").startswith(b"%PDF"))
        libro = load_workbook(BytesIO(self.generar("xlsx")))
        resumen = {f[0].value: f[1].value for f in libro["Resumen"].iter_rows(min_row=4)}
        self.assertEqual(resumen["Boletos vendidos"], 4)
        celda = libro["Por procedencia"]["A2"]
        self.assertEqual((celda.data_type, celda.value), ("s", "=1+1 <b>&"))
        xml = ET.fromstring(self.generar("xml"))
        self.assertEqual(xml.find(".//indicador[@nombre='Boletos vendidos']").text, "4")
        self.assertEqual(Reporte.objects.filter(generado_por=self.gestor).count(), 3)

    def test_acceso_y_fechas(self):  # RN-15
        url = reverse("reportes:panel")
        malas = {"fecha_inicio": self.hoy, "fecha_fin": self.hoy - timedelta(days=1)}
        self.assertContains(self.client.get(url, malas), "Debe ser igual o posterior")
        self.assertContains(self.client.get(url), "Boletos vendidos")
        self.client.force_login(self.usuario(roles.TURISTA))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(reverse("reportes:generar"), {}).status_code, 403)
