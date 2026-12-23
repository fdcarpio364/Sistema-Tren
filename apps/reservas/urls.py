from django.urls import path

from . import views

app_name = "reservas"
urlpatterns = [
    path("", views.mis_reservas, name="mis_reservas"),
    path("viaje/<int:viaje_id>/", views.reservar, name="reservar"),
    path("recuperar/", views.recuperar, name="recuperar"),
    path("boleteria/", views.boleteria, name="boleteria"),
    path("<uuid:token>/", views.detalle, name="detalle"),
    path("<uuid:token>/cancelar/", views.cancelar, name="cancelar"),
    path("<uuid:token>/cobrar/", views.cobrar, name="cobrar"),
    path("<uuid:token>/boletos.pdf", views.descargar_boletos, name="boletos_pdf"),
]
