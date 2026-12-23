from django.urls import path

from . import views

app_name = "abordaje"
urlpatterns = [
    path("", views.validar, name="validar"),
    path("viaje/<int:viaje_id>/", views.control, name="control"),
]
