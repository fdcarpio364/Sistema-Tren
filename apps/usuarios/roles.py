"""Roles del caso de estudio (sección 8) y permisos iniciales de cada uno.

El administrador puede cambiar los permisos después desde «Roles y permisos»;
volver a ejecutar `crear_roles` no pisa esos cambios.
"""

from django.contrib.auth.models import Group, Permission

TURISTA = "Turista"
BOLETERIA = "Operador de boletería"
CONTROL = "Personal de control"
FERROVIARIO = "Operador ferroviario"
ADMINISTRADOR = "Administrador del sistema"
SEGURIDAD = "Administrador de seguridad"
SOPORTE = "Soporte técnico"
INSTITUCIONAL = "Gestor institucional"

PERMISOS_INICIALES = {
    TURISTA: [],
    BOLETERIA: ["reservas.vender_boleteria", "boletos.view_boleto"],
    CONTROL: ["abordaje.validar_boleto", "incidencias.reportar_incidencia"],
    FERROVIARIO: ["viajes.operar_viaje", "incidencias.reportar_incidencia"],
    ADMINISTRADOR: [
        "usuarios.gestionar_accesos",
        "viajes.gestionar_oferta",
        "viajes.operar_viaje",
        "configuracion.change_parametro",
        "boletos.view_boleto",
    ],
    SEGURIDAD: ["auditoria.view_registroauditoria"],
    SOPORTE: ["incidencias.atender_incidencia"],
    INSTITUCIONAL: ["reportes.consultar_indicadores"],
}

# Permisos que se muestran al administrador, con un nombre comprensible.
PERMISOS_VISIBLES = {
    "usuarios.gestionar_accesos": "Gestionar usuarios, roles y permisos",
    "viajes.gestionar_oferta": "Configurar rutas, viajes y tarifas",
    "viajes.operar_viaje": "Consultar operación, ocupación y pasajeros",
    "configuracion.change_parametro": "Cambiar políticas de reserva y venta",
    "reservas.vender_boleteria": "Reservar y cobrar en boletería",
    "boletos.view_boleto": "Consultar todos los boletos",
    "abordaje.validar_boleto": "Validar boletos y registrar abordajes",
    "incidencias.reportar_incidencia": "Reportar incidencias",
    "incidencias.atender_incidencia": "Atender y resolver incidencias",
    "reportes.consultar_indicadores": "Consultar indicadores y generar reportes",
    "auditoria.view_registroauditoria": "Consultar la auditoría",
}


def permisos_por_codigo(codigos):
    encontrados = {}
    for permiso in Permission.objects.select_related("content_type"):
        codigo = f"{permiso.content_type.app_label}.{permiso.codename}"
        if codigo in codigos:
            encontrados[codigo] = permiso
    faltantes = set(codigos) - set(encontrados)
    if faltantes:
        raise LookupError(f"Permisos inexistentes: {sorted(faltantes)}. Ejecuta las migraciones.")
    return encontrados


def crear_roles(restablecer=False):
    permisos = permisos_por_codigo(PERMISOS_VISIBLES)
    for nombre, codigos in PERMISOS_INICIALES.items():
        grupo, creado = Group.objects.get_or_create(name=nombre)
        if creado or restablecer:
            grupo.permissions.set([permisos[c] for c in codigos])
