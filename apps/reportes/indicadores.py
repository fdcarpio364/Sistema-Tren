"""Clase Indicador del diagrama: se calcula, no se almacena.

El período se refiere a la fecha de salida del viaje.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.boletos.models import Boleto
from apps.reservas.models import Reserva
from apps.viajes.models import TipoPasajero, Viaje


@dataclass
class Indicadores:
    viajes: int = 0
    viajes_cancelados: int = 0
    boletos: int = 0
    abordajes: int = 0
    ingresos: Decimal = Decimal("0.00")
    capacidad: int = 0
    reservas_no_concretadas: int = 0
    porcentaje_web: float = 0
    por_tipo: list = field(default_factory=list)
    por_procedencia: list = field(default_factory=list)
    por_horario: list = field(default_factory=list)
    por_viaje: list = field(default_factory=list)

    @property
    def ocupacion(self):
        return round(100 * self.boletos / self.capacidad, 1) if self.capacidad else 0

    def resumen(self):
        """Pares (nombre, valor) que comparten la pantalla y los tres formatos."""
        return [
            ("Viajes realizados o programados", self.viajes),
            ("Viajes cancelados", self.viajes_cancelados),
            ("Boletos vendidos", self.boletos),
            ("Pasajeros que abordaron", self.abordajes),
            ("Ingresos por boletos (USD)", self.ingresos),
            ("Ocupación (%)", self.ocupacion),
            ("Boletos vendidos por la web (%)", self.porcentaje_web),
            ("Reservas vencidas o canceladas", self.reservas_no_concretadas),
        ]

    def grupos(self):
        return [
            ("Por tipo de pasajero", self.por_tipo),
            ("Por procedencia", self.por_procedencia),
            ("Por hora de salida", self.por_horario),
            ("Por viaje", self.por_viaje),
        ]


def calcular(inicio, fin, ruta=None):
    todos = Viaje.objects.filter(salida__date__range=(inicio, fin)).exclude(
        estado=Viaje.Estado.BORRADOR
    )
    if ruta:
        todos = todos.filter(ruta=ruta)
    # Los viajes cancelados se cuentan aparte: su dinero está pendiente de devolver.
    viajes = todos.exclude(estado=Viaje.Estado.CANCELADO)
    boletos = Boleto.objects.filter(viaje__in=viajes).exclude(estado=Boleto.Estado.CANCELADO)
    total = boletos.aggregate(
        n=Count("pk"),
        abordajes=Count("pk", filter=Q(estado=Boleto.Estado.UTILIZADO)),
        web=Count("pk", filter=Q(pasajero__reserva__canal=Reserva.Canal.WEB)),
        ingresos=Sum("precio"),
    )
    oferta = viajes.aggregate(n=Count("pk"), capacidad=Sum("capacidad"))

    vigentes = ~Q(boletos__estado=Boleto.Estado.CANCELADO)
    horarios, por_viaje = {}, []
    con_ventas = viajes.annotate(n=Count("boletos", filter=vigentes)).select_related("ruta")
    for viaje in con_ventas.order_by("salida"):
        salida = timezone.localtime(viaje.salida)
        hora = f"{salida:%H:%M}"
        horarios[hora] = horarios.get(hora, 0) + viaje.n
        por_viaje.append((f"{viaje.ruta} {salida:%d/%m/%Y %H:%M}", viaje.n))

    def agrupar(campo):
        return list(boletos.order_by().values_list(campo).annotate(n=Count("pk")).order_by("-n", campo))

    return Indicadores(
        viajes=oferta["n"],
        viajes_cancelados=todos.filter(estado=Viaje.Estado.CANCELADO).count(),
        boletos=total["n"],
        abordajes=total["abordajes"],
        ingresos=total["ingresos"] or Decimal("0.00"),
        capacidad=oferta["capacidad"] or 0,
        porcentaje_web=round(100 * total["web"] / total["n"], 1) if total["n"] else 0,
        reservas_no_concretadas=Reserva.objects.filter(viaje__in=todos)
        .filter(
            Q(estado__in=[Reserva.Estado.VENCIDA, Reserva.Estado.CANCELADA])
            | Q(estado=Reserva.Estado.PENDIENTE, vence_en__lte=timezone.now())
        )
        .count(),
        por_tipo=[(TipoPasajero(t).label, n) for t, n in agrupar("pasajero__tipo")],
        por_procedencia=agrupar("pasajero__procedencia"),
        por_horario=sorted(horarios.items(), key=lambda par: -par[1]),
        por_viaje=por_viaje,
    )
