from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.IngresoView.as_view(), name="login"),
    path("salir/", views.SalidaView.as_view(), name="logout"),
    path("sesion/mantener/", views.mantener_sesion, name="mantener_sesion"),
]
