from django.urls import path, re_path

from . import views

app_name = "viajes"
urlpatterns = [
    path("", views.portada, name="portada"),
    path("oferta/", views.panel, name="panel"),
    path("oferta/viaje/<int:pk>/publicar/", views.publicar, name="publicar"),
    re_path(r"^oferta/(?P<tipo>estacion|ruta|tarifa|viaje)/nuevo/$", views.editar, name="crear"),
    re_path(
        r"^oferta/(?P<tipo>estacion|ruta|tarifa|viaje)/(?P<pk>\d+)/$", views.editar, name="editar"
    ),
    path("operacion/", views.operacion, name="operacion"),
    path("operacion/<int:pk>/", views.detalle_operacion, name="detalle_operacion"),
]
