from django.urls import path

from . import views

app_name = "incidencias"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/atender/", views.atender, name="atender"),
    path("viaje/<int:viaje_id>/nueva/", views.crear, name="crear"),
    path("viaje/<int:viaje_id>/avanzar/", views.avanzar, name="avanzar"),
]
