"""Admin de solo lectura para desarrollo. En prod no se registra (A01: el admin no ve datos)."""

from django.conf import settings
from django.contrib import admin

from .models import (
    Libro,
    NotaMarginal,
    Participante,
    Partida,
    PartidaBautismo,
    PartidaConfirmacion,
    PartidaMatrimonio,
    Persona,
)


class SoloLectura(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ParticipanteInline(admin.TabularInline):
    model = Participante
    extra = 0
    can_delete = False
    readonly_fields = ("rol", "nombre_texto", "persona")

    def has_add_permission(self, request, obj=None):
        return False


if settings.ADMIN_SACRAMENTOS_HABILITADO:

    @admin.register(Libro)
    class LibroAdmin(SoloLectura):
        list_display = ("__str__", "parroquia", "anio_inicio", "anio_fin", "es_demo")
        list_filter = ("tipo_sacramento", "parroquia")

    @admin.register(Persona)
    class PersonaAdmin(SoloLectura):
        list_display = ("nombre_completo", "rut", "es_demo")
        search_fields = ("nombre_normalizado", "rut")

    class PartidaAdminBase(SoloLectura):
        list_display = ("__str__", "folio", "fecha_sacramento", "persona", "estado", "es_demo")
        list_filter = ("estado", "libro__parroquia")
        inlines = [ParticipanteInline]

    for modelo in (Partida, PartidaBautismo, PartidaConfirmacion, PartidaMatrimonio):
        admin.site.register(modelo, PartidaAdminBase)
    admin.site.register(NotaMarginal, SoloLectura)
