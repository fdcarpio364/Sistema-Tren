"""Pruebas del flujo principal. Cada una indica el requisito o la regla que verifica."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless
from uuid import uuid4

from django.contrib.auth.models import Group
from django.core import mail
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.abordaje.models import Abordaje
from apps.abordaje.services import registrar_abordaje, validar
from apps.auditoria.models import RegistroAuditoria
from apps.boletos.models import Boleto
from apps.configuracion.models import Parametro
from apps.pagos.models import Pago
from apps.pagos.pasarela import PasarelaSimulada
from apps.pagos.services import cobrar_efectivo, iniciar_pago
from apps.reservas.forms import cedula_valida
from apps.reservas.models import Pasajero, Reserva
from apps.reservas.services import ReservaError, crear_reserva, vencer_reservas
from apps.usuarios import roles
from apps.usuarios.models import Usuario
from apps.viajes.models import Estacion, Ruta, Tarifa, Viaje

CLAVE = "Clave-segura-9"
CONTACTO = {"contacto_nombre": "Ana", "contacto_email": "ana@example.com", "contacto_telefono": "0990000000"}


def pasajero(tipo="nacional", nombre="Ana Pérez", documento="1710034065"):
    return {
        "nombre_completo": nombre,
        "tipo": tipo,
        "tipo_documento": "cedula",
        "documento": documento,
        "procedencia": "Quito",
    }


class Base:
    def crear_datos(self, capacidad=10):
        roles.crear_roles()
        origen = Estacion.objects.create(nombre="Ibarra", ciudad="Ibarra")
        destino = Estacion.objects.create(nombre="Salinas", ciudad="Salinas")
        self.ruta = Ruta.objects.create(nombre="Ibarra–Salinas", origen=origen, destino=destino)
        hoy = timezone.localdate()
        for tipo, valor in (("nacional", 20), ("extranjero", 40), ("nino", 10)):
            Tarifa.objects.create(ruta=self.ruta, tipo_pasajero=tipo, valor=valor, vigente_desde=hoy)
        fin_del_dia = timezone.localtime().replace(hour=23, minute=59, second=59, microsecond=0)
        self.viaje = Viaje.objects.create(
            ruta=self.ruta, salida=fin_del_dia, capacidad=capacidad, estado="programado"
        )

    def usuario(self, rol, correo=None):
        u = Usuario.objects.create_user(
            correo or f"{uuid4().hex}@example.com", CLAVE, nombre_completo=rol
        )
        u.groups.add(Group.objects.get(name=rol))
        return u

    def reservar(self, cantidad=1, **extra):
        return crear_reserva(
            viaje_id=self.viaje.pk,
            pasajeros=[pasajero(nombre=f"P{i}") for i in range(cantidad)],
            contacto=CONTACTO,
            **extra,
        )

    def avisar(self, pago, estado="aprobado", transaccion="T-1", **cambios):
        cuerpo, _ = PasarelaSimulada().crear_aviso(pago, estado, transaccion)
        datos = {**json.loads(cuerpo), **cambios}
        cuerpo = json.dumps(datos).encode()
        return self.client.post(
            reverse("pagos:notificacion"),
            cuerpo,
            content_type="application/json",
            headers={"X-Firma": PasarelaSimulada.firmar(cuerpo)},
        )

    def vencer(self, reserva):
        Reserva.objects.filter(pk=reserva.pk).update(vence_en=timezone.now() - timedelta(seconds=1))


class ReservasTest(Base, TestCase):
    def setUp(self):
        self.crear_datos(capacidad=3)

    def test_retiene_cupos_y_rechaza_si_no_alcanzan(self):  # RF-004_01, RN-01, RN-02
        self.reservar(2)
        self.assertEqual(self.viaje.contar_disponibles(), 1)
        with self.assertRaises(ReservaError):
            self.reservar(2)
        self.assertEqual(Reserva.objects.count(), 1)
        self.assertEqual(self.viaje.contar_disponibles(), 1)

    def test_vencimiento_libera_una_sola_vez(self):  # RF-004_02, RN-08
        reserva = self.reservar(2)
        self.vencer(reserva)
        self.assertEqual(self.viaje.contar_disponibles(), 3)
        self.assertEqual(vencer_reservas(), 1)
        self.assertEqual(vencer_reservas(), 0)
        self.assertEqual(self.viaje.contar_disponibles(), 3)

    def test_total_suma_tarifa_de_cada_pasajero(self):  # RF-004_04, RN-09
        reserva = crear_reserva(
            viaje_id=self.viaje.pk,
            pasajeros=[pasajero("nacional"), pasajero("extranjero"), pasajero("nino")],
            contacto=CONTACTO,
        )
        self.assertEqual(reserva.total, Decimal("70"))
        Tarifa.objects.update(valor=99)
        reserva.refresh_from_db()
        self.assertEqual(reserva.total, Decimal("70"))

    def test_plazo_configurable(self):  # RU-29
        Parametro.objects.create(pk="minutos_reserva", valor=5)
        restante = self.reservar().vence_en - timezone.now()
        self.assertLessEqual(restante, timedelta(minutes=5))

    def test_borrador_no_se_vende(self):  # RN-22
        Viaje.objects.update(estado="borrador")
        with self.assertRaises(ReservaError):
            self.reservar()
        self.assertNotContains(self.client.get("/"), "Reservar para el")

    def test_documento_cifrado_en_la_base(self):  # secciones 12 y 14.1
        self.reservar()
        with connection.cursor() as c:
            c.execute("SELECT documento FROM reservas_pasajero")
            self.assertNotIn("1710034065", c.fetchone()[0])
        self.assertEqual(Pasajero.objects.get().documento, "1710034065")

    def test_cedula(self):
        self.assertTrue(cedula_valida("1710034065"))
        for mala in ("1710034066", "9910034065", "171003406", "abcdefghij"):
            self.assertFalse(cedula_valida(mala))


class CompraWebTest(Base, TestCase):
    def setUp(self):
        self.crear_datos()

    def enviar(self, **cambios):
        datos = {
            "p-TOTAL_FORMS": "1",
            "p-INITIAL_FORMS": "0",
            **{f"p-0-{k}": v for k, v in pasajero().items()},
            **CONTACTO,
            **cambios,
        }
        return self.client.post(reverse("reservas:reservar", args=[self.viaje.pk]), datos)

    def test_invitado_compra_de_principio_a_fin(self):  # RU-02 a RU-09, RNF-09
        self.assertContains(self.client.get("/"), "Reservar para el")
        self.enviar()
        reserva = Reserva.objects.get()
        detalle = reverse("reservas:detalle", args=[reserva.token])
        self.assertContains(self.client.get(detalle), "Pagar con tarjeta")
        pagina = self.client.post(reverse("pagos:pagar", args=[reserva.token])).url
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(pagina, {"accion": "aprobar"})
        boleto = Boleto.objects.get()
        self.assertContains(self.client.get(detalle), boleto.codigo_legible)
        pdf = self.client.get(reverse("reservas:boletos_pdf", args=[reserva.token]))
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(mail.outbox[0].to, ["ana@example.com"])
        self.assertEqual(len(mail.outbox[0].attachments), 1)

    def test_tarifa_de_nino_exige_edad(self):  # RN-10
        hoy = timezone.localdate()
        self.assertContains(self.enviar(**{"p-0-tipo": "nino"}), "Es necesaria")
        self.assertContains(
            self.enviar(**{"p-0-tipo": "nino", "p-0-fecha_nacimiento": f"{hoy.year - 30}-01-01"}),
            "Aplica hasta los 11",
        )
        self.enviar(**{"p-0-tipo": "nino", "p-0-fecha_nacimiento": f"{hoy.year - 6}-01-01"})
        self.assertEqual(Reserva.objects.get().total, Decimal("10"))

    def test_formulario_vacio_no_crea_reserva(self):
        respuesta = self.enviar(**{"p-0-nombre_completo": "", "p-0-documento": "", "p-0-procedencia": ""})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_recuperar_reserva(self):
        reserva = self.reservar()
        url = reverse("reservas:recuperar")
        self.assertContains(self.client.post(url, {"codigo": reserva.codigo, "email": "x@x.com"}), "No encontramos")
        bien = self.client.post(url, {"codigo": reserva.codigo.lower(), "email": "ANA@example.com"})
        self.assertRedirects(bien, reverse("reservas:detalle", args=[reserva.token]))


class PagosTest(Base, TestCase):
    def setUp(self):
        self.crear_datos()
        self.r = self.reservar(2)
        self.pago = iniciar_pago(self.r.pk)

    def estado(self):
        self.pago.refresh_from_db()
        self.r.refresh_from_db()
        return self.pago.estado, self.r.estado, Boleto.objects.count()

    def test_aprobado_emite_y_repetido_no_duplica(self):  # RF-005_02, RF-005_03, RF-006_02
        for _ in range(3):
            self.assertEqual(self.avisar(self.pago).status_code, 200)
        self.assertEqual(self.estado(), ("aprobado", "pagada", 2))
        self.assertEqual(self.viaje.contar_disponibles(), 8)
        self.assertEqual(len({b.codigo for b in Boleto.objects.all()}), 2)

    def test_rechazado_permite_reintentar(self):
        self.avisar(self.pago, "rechazado")
        self.assertEqual(self.estado(), ("rechazado", "pendiente", 0))
        self.avisar(iniciar_pago(self.r.pk), transaccion="T-2")
        self.assertEqual(Boleto.objects.count(), 2)

    def test_pendiente_no_confirma(self):  # RF-005_01
        self.avisar(self.pago, "pendiente")
        self.assertEqual(self.estado(), ("iniciado", "pendiente", 0))

    def test_monto_distinto_no_confirma(self):
        self.avisar(self.pago, monto="1.00")
        self.assertEqual(self.estado(), ("por_devolver", "pendiente", 0))

    def test_referencia_ajena_y_firma_falsa(self):
        self.assertEqual(self.avisar(self.pago, referencia=str(uuid4())).status_code, 409)
        falsa = self.client.post(
            reverse("pagos:notificacion"), b"{}", content_type="application/json", headers={"X-Firma": "no"}
        )
        self.assertEqual(falsa.status_code, 400)
        self.assertEqual(self.estado(), ("iniciado", "pendiente", 0))
        registros = RegistroAuditoria.objects.filter(resultado="rechazo")
        self.assertEqual({r.accion for r in registros}, {"pago.aviso_rechazado", "pago.aviso_invalido"})
        self.assertEqual({r.actor for r in registros}, {"Pasarela de pagos"})

    def test_pago_tardio_con_cupos_se_acepta(self):
        self.vencer(self.r)
        vencer_reservas()
        self.avisar(self.pago)
        self.assertEqual(self.estado(), ("aprobado", "pagada", 2))

    def test_pago_tardio_sin_cupos_se_devuelve(self):  # RN-02
        self.vencer(self.r)
        Viaje.objects.update(capacidad=8)
        self.reservar(7)
        self.avisar(self.pago)
        self.assertEqual(self.estado()[0], "por_devolver")
        self.assertEqual(Boleto.objects.count(), 0)

    def test_dos_pagos_aprobados_solo_confirman_una_compra(self):
        otro = iniciar_pago(self.r.pk)
        self.avisar(self.pago)
        self.avisar(otro, transaccion="T-2")
        otro.refresh_from_db()
        self.assertEqual(otro.estado, "por_devolver")
        self.assertEqual(Boleto.objects.count(), 2)

    @override_settings(PASARELA_SIMULADA_HABILITADA=False)
    def test_pasarela_simulada_no_existe_fuera_de_desarrollo(self):
        url = reverse("pagos:simulada", args=[self.pago.referencia])
        self.assertEqual(self.client.post(url, {"accion": "aprobar"}).status_code, 404)
        self.assertEqual(Boleto.objects.count(), 0)


class AbordajeTest(Base, TestCase):
    def setUp(self):
        self.crear_datos()
        self.control = self.usuario(roles.CONTROL)
        cobrar_efectivo(self.reservar().pk, self.usuario(roles.BOLETERIA))
        self.boleto = Boleto.objects.get()

    def test_validar_no_marca_y_confirmar_solo_una_vez(self):  # RF-007_01, RF-007_03, RN-05
        codigo = str(self.boleto.codigo)
        self.assertTrue(validar(codigo, self.viaje).valido)
        self.boleto.refresh_from_db()
        self.assertEqual(self.boleto.estado, "emitido")
        self.assertTrue(registrar_abordaje(codigo, self.viaje, self.control).valido)
        segundo = registrar_abordaje(codigo, self.viaje, self.control)
        self.assertFalse(segundo.valido)
        self.assertIn("ya utilizado", segundo.mensaje)
        self.assertEqual(Abordaje.objects.count(), 1)

    def test_codigo_manual_y_rechazos(self):  # RU-20, RN-06, RN-13
        self.assertTrue(validar(self.boleto.codigo_legible.lower(), self.viaje).valido)
        self.assertFalse(validar("NOEXISTE", self.viaje).valido)
        self.assertFalse(validar("", self.viaje).valido)
        otro = Viaje.objects.create(
            ruta=self.ruta, salida=self.viaje.salida + timedelta(days=1), capacidad=5, estado="programado"
        )
        self.assertIn("otro viaje", validar(str(self.boleto.codigo), otro).mensaje)
        Boleto.objects.update(estado="cancelado")
        self.assertIn("cancelado", validar(str(self.boleto.codigo), self.viaje).mensaje)

    def test_pantalla_de_control(self):
        self.client.force_login(self.control)
        url = reverse("abordaje:control", args=[self.viaje.pk])
        self.assertContains(self.client.post(url, {"codigo": self.boleto.codigo_manual}), "Confirmar abordaje")
        datos = {"codigo": str(self.boleto.codigo), "accion": "confirmar"}
        self.assertContains(self.client.post(url, datos, follow=True), "Abordaje registrado")
        self.assertContains(self.client.post(url, datos, follow=True), "ya utilizado")


class AccesoTest(Base, TestCase):
    def setUp(self):
        self.crear_datos()

    def test_registro_crea_turista_y_valida_clave(self):  # RF-001_01
        url = reverse("usuarios:registro")
        datos = {"nombre_completo": "Luz", "email": "Luz@Example.com"}
        self.client.post(url, {**datos, "password1": "sinnumero", "password2": "sinnumero"})
        self.assertEqual(Usuario.objects.count(), 0)
        self.client.post(url, {**datos, "password1": CLAVE, "password2": CLAVE})
        usuario = Usuario.objects.get()
        self.assertEqual((usuario.email, usuario.nombres_roles), ("luz@example.com", "Turista"))
        self.client.logout()
        self.assertContains(
            self.client.post(url, {**datos, "password1": CLAVE, "password2": CLAVE}), "Ya existe"
        )

    def test_permisos_por_rol_en_solicitudes_directas(self):  # RF-002_03, RN-15, RNF-06
        paginas = {
            "viajes:panel": {roles.ADMINISTRADOR},
            "usuarios:lista": {roles.ADMINISTRADOR},
            "configuracion:editar": {roles.ADMINISTRADOR},
            "viajes:operacion": {roles.ADMINISTRADOR, roles.FERROVIARIO},
            "boletos:lista": {roles.ADMINISTRADOR, roles.BOLETERIA},
            "reservas:boleteria": {roles.BOLETERIA},
            "auditoria:lista": {roles.SEGURIDAD},
            "reportes:panel": {roles.INSTITUCIONAL},
            "incidencias:lista": {roles.CONTROL, roles.FERROVIARIO, roles.SOPORTE},
            "abordaje:validar": {roles.CONTROL},
        }
        for rol in roles.PERMISOS_INICIALES:
            self.client.force_login(self.usuario(rol))
            for pagina, permitidos in paginas.items():
                with self.subTest(rol=rol, pagina=pagina):
                    codigo = self.client.get(reverse(pagina)).status_code
                    self.assertEqual(codigo == 403, rol not in permitidos)
        reserva = self.reservar()
        self.client.force_login(self.usuario(roles.TURISTA))
        self.assertEqual(self.client.post(reverse("reservas:cobrar", args=[reserva.token])).status_code, 403)
        self.assertEqual(Pago.objects.count(), 0)

    def test_reserva_ajena_no_se_ve(self):  # RN-19
        duena = self.usuario(roles.TURISTA)
        url = reverse("reservas:detalle", args=[self.reservar(usuario=duena).token])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.usuario(roles.TURISTA))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(duena)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_quitar_permiso_tiene_efecto_y_queda_auditado(self):  # RF-002_02, RN-20
        admin = self.usuario(roles.ADMINISTRADOR)
        rol = Group.objects.get(name=roles.CONTROL)
        self.client.force_login(admin)
        self.client.post(reverse("usuarios:editar_rol", args=[rol.pk]), {"permisos": []})
        registro = RegistroAuditoria.objects.get(accion="rol.modificar_permisos")
        self.assertEqual(registro.usuario, admin)
        self.assertIn("abordaje.validar_boleto", registro.detalle["anterior"])
        self.client.force_login(self.usuario(roles.CONTROL))
        self.assertEqual(self.client.get(reverse("abordaje:validar")).status_code, 403)

    def test_cuenta_desactivada_y_bloqueo_por_intentos(self):  # RF-001_03, RF-002_01
        url = reverse("usuarios:ingresar")
        u = self.usuario(roles.TURISTA, "a@example.com")
        self.client.force_login(u)
        self.client.post(reverse("usuarios:desactivar"), {"password": CLAVE})
        self.client.post(url, {"username": u.email, "password": CLAVE})
        self.assertNotIn("_auth_user_id", self.client.session)
        v = self.usuario(roles.TURISTA, "b@example.com")
        for _ in range(5):
            self.client.post(url, {"username": v.email, "password": "mala"})
        self.assertContains(self.client.post(url, {"username": v.email, "password": CLAVE}), "Demasiados")

    def test_auditoria_no_se_modifica(self):
        self.reservar()
        registro = RegistroAuditoria.objects.first()
        with self.assertRaises(TypeError):
            registro.save()
        with self.assertRaises(TypeError):
            registro.delete()

    def test_oferta_crear_publicar_y_proteger_capacidad(self):  # RF-003_03, RU-30
        self.client.force_login(self.usuario(roles.ADMINISTRADOR))
        salida = timezone.localtime() + timedelta(days=5)
        self.client.post(
            reverse("viajes:crear", args=["viaje"]),
            {"ruta": self.ruta.pk, "salida": f"{salida:%Y-%m-%dT%H:%M}", "capacidad": 50},
        )
        nuevo = Viaje.objects.get(capacidad=50)
        self.assertEqual(nuevo.estado, "borrador")
        self.client.post(reverse("viajes:publicar", args=[nuevo.pk]))
        nuevo.refresh_from_db()
        self.assertEqual(nuevo.estado, "programado")
        self.reservar(3)
        editar = reverse("viajes:editar", args=["viaje", self.viaje.pk])
        self.assertContains(self.client.post(editar, {"capacidad": 2}), "Ya hay 3 cupos")
        self.client.post(editar, {"capacidad": 4})
        self.viaje.refresh_from_db()
        self.assertEqual(self.viaje.capacidad, 4)

    def test_ocupacion_no_cuenta_dos_veces(self):  # RF-008_02: 10, 3, 5, 2 y 2
        operador = self.usuario(roles.FERROVIARIO)
        cobrar_efectivo(self.reservar(5).pk, operador)
        self.reservar(3)
        for boleto in Boleto.objects.all()[:2]:
            registrar_abordaje(str(boleto.codigo), self.viaje, operador)
        self.client.force_login(operador)
        c = self.client.get(reverse("viajes:detalle_operacion", args=[self.viaje.pk])).context
        cifras = (c["viaje"].capacidad, c["retenidos"], c["vendidos"], c["abordados"], c["viaje"].disponibles)
        self.assertEqual(cifras, (10, 3, 5, 2, 2))


@skipUnless(connection.vendor == "postgresql", "SQLite no bloquea filas")
class ConcurrenciaTest(Base, TransactionTestCase):
    def en_paralelo(self, funcion, veces):
        def tarea(_):
            try:
                return funcion()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(veces) as grupo:
            return list(grupo.map(tarea, range(veces)))

    def test_veinte_solicitudes_para_cinco_cupos(self):  # RF-004_03, RNF-04 (10 repeticiones)
        self.crear_datos(capacidad=5)

        def intentar():
            try:
                self.reservar()
                return True
            except ReservaError:
                return False

        for _ in range(10):
            Pasajero.objects.all().delete()
            Reserva.objects.all().delete()
            self.assertEqual(self.en_paralelo(intentar, 20).count(True), 5)
            self.assertEqual(self.viaje.contar_disponibles(), 0)

    def test_dos_dispositivos_confirman_el_mismo_boleto(self):  # RF-007_03
        self.crear_datos()
        control = self.usuario(roles.CONTROL)
        cobrar_efectivo(self.reservar().pk, control)
        codigo = str(Boleto.objects.get().codigo)
        respuestas = self.en_paralelo(lambda: registrar_abordaje(codigo, self.viaje, control).valido, 6)
        self.assertEqual(respuestas.count(True), 1)
        self.assertEqual(Abordaje.objects.count(), 1)

    def test_aviso_de_pago_simultaneo(self):  # RF-005_03
        self.crear_datos()
        pago = iniciar_pago(self.reservar(2).pk)
        codigos = self.en_paralelo(lambda: self.avisar(pago).status_code, 6)
        self.assertEqual(set(codigos), {200})
        self.assertEqual(Boleto.objects.count(), 2)
