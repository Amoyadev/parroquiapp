from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from apps.core.views import health

urlpatterns = [
    path("health/", health, name="health"),
    path(settings.ADMIN_URL, admin.site.urls),
    path("", include("apps.cuentas.urls")),
    path("", include("apps.core.urls")),
    path("", include("apps.sacramentos.urls")),
    path("", include("apps.certificados.urls")),
    path("", include("apps.liturgia.urls")),
]
