from django.urls import path

from . import views
from .models import TipoSacramento

urlpatterns = [
    path("bautizos/", views.BuscarView.as_view(tipo=TipoSacramento.BAUTISMO), name="bautizos"),
    path(
        "confirmacion/",
        views.BuscarView.as_view(tipo=TipoSacramento.CONFIRMACION),
        name="confirmacion",
    ),
    path(
        "matrimonio/", views.BuscarView.as_view(tipo=TipoSacramento.MATRIMONIO), name="matrimonio"
    ),
    path("partida/<uuid:pk>/", views.FichaView.as_view(), name="ficha"),
]
