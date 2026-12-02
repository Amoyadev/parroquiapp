from django.urls import path

from . import views

urlpatterns = [
    path("partida/<uuid:pk>/emitir/", views.EmitirView.as_view(), name="emitir"),
    path("certificados/<uuid:pk>/", views.CertificadoView.as_view(), name="certificado"),
]
