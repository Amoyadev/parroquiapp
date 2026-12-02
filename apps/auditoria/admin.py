from django.contrib import admin

from .models import EventoAuditoria


@admin.register(EventoAuditoria)
class EventoAuditoriaAdmin(admin.ModelAdmin):
    """Solo lectura: sin alta, cambio ni borrado."""

    list_display = ("creado_en", "tipo", "usuario", "objeto_tipo", "ip")
    list_filter = ("tipo",)
    readonly_fields = [f.name for f in EventoAuditoria._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
