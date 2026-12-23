from django.urls import path

from . import views

app_name = "pagos"
urlpatterns = [
    path("reserva/<uuid:token>/", views.pagar, name="pagar"),
    path("notificacion/", views.notificacion, name="notificacion"),
    path("simulada/<uuid:referencia>/", views.simulada, name="simulada"),
]
