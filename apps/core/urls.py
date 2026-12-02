from django.urls import path

from . import views

urlpatterns = [
    path("", views.InicioView.as_view(), name="inicio"),
    path("bautizos/", views.ProximamenteView.as_view(sacramento="bautizos"), name="bautizos"),
    path(
        "confirmacion/",
        views.ProximamenteView.as_view(sacramento="confirmacion"),
        name="confirmacion",
    ),
    path("matrimonio/", views.ProximamenteView.as_view(sacramento="matrimonio"), name="matrimonio"),
]
