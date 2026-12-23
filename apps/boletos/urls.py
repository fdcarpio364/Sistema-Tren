from django.urls import path

from . import views

app_name = "boletos"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("<uuid:codigo>/", views.detalle, name="detalle"),
]
