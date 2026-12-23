"""Adaptadores de la pasarela de pagos (interfaz IPasarelaPago del diagrama de clases).

El resto del sistema solo conoce `PasarelaPago`. Para conectar un proveedor real se
escribe otra clase con estos dos métodos y se cambia PASARELA_PAGOS en el archivo .env.
"""

import hashlib
import hmac
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.conf import settings
from django.urls import reverse
from django.utils.module_loading import import_string


class NotificacionInvalida(Exception):
    pass


@dataclass(frozen=True)
class ResultadoPago:
    referencia: UUID
    transaccion: str
    estado: str  # "aprobado", "rechazado" o "pendiente"
    monto: Decimal


class PasarelaPago(ABC):
    @abstractmethod
    def iniciar_cobro(self, pago) -> str:
        """Devuelve la dirección donde el comprador completa el pago."""

    @abstractmethod
    def leer_notificacion(self, cuerpo: bytes, firma: str) -> ResultadoPago:
        """Comprueba que el aviso sea auténtico y devuelve su contenido."""


class PasarelaSimulada(PasarelaPago):
    """Imita a un proveedor: página de pago propia y avisos firmados con HMAC-SHA256."""

    def iniciar_cobro(self, pago):
        return reverse("pagos:simulada", args=[pago.referencia])

    @staticmethod
    def firmar(cuerpo):
        return hmac.new(settings.PASARELA_SECRETO.encode(), cuerpo, hashlib.sha256).hexdigest()

    def crear_aviso(self, pago, estado, transaccion):
        cuerpo = json.dumps(
            {
                "referencia": str(pago.referencia),
                "transaccion": transaccion,
                "estado": estado,
                "monto": str(pago.monto),
            }
        ).encode()
        return cuerpo, self.firmar(cuerpo)

    def leer_notificacion(self, cuerpo, firma):
        if not settings.PASARELA_SECRETO or not hmac.compare_digest(
            self.firmar(cuerpo).encode(), firma.encode()
        ):
            raise NotificacionInvalida("Firma incorrecta")
        try:
            datos = json.loads(cuerpo)
            resultado = ResultadoPago(
                referencia=UUID(datos["referencia"]),
                transaccion=str(datos["transaccion"])[:100],
                estado=datos["estado"],
                monto=Decimal(datos["monto"]),
            )
        except (ValueError, KeyError, TypeError, AttributeError, InvalidOperation) as error:
            raise NotificacionInvalida("Contenido incorrecto") from error
        if resultado.estado not in {"aprobado", "rechazado", "pendiente"} or not resultado.transaccion:
            raise NotificacionInvalida("Contenido incorrecto")
        return resultado


def obtener_pasarela() -> PasarelaPago:
    return import_string(settings.PASARELA_PAGOS)()
