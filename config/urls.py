from django.urls import include, path

urlpatterns = [
    path("", include("apps.viajes.urls")),
    path("cuenta/", include("apps.usuarios.urls")),
    path("reservas/", include("apps.reservas.urls")),
    path("pagos/", include("apps.pagos.urls")),
    path("boletos/", include("apps.boletos.urls")),
    path("abordaje/", include("apps.abordaje.urls")),
    path("incidencias/", include("apps.incidencias.urls")),
    path("reportes/", include("apps.reportes.urls")),
    path("auditoria/", include("apps.auditoria.urls")),
    path("parametros/", include("apps.configuracion.urls")),
]
