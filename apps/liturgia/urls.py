from django.urls import path

from . import views

urlpatterns = [path("informacion/", views.InformacionView.as_view(), name="informacion")]
