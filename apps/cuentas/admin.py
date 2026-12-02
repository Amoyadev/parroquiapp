from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "is_active", "is_staff")
    filter_horizontal = ("groups", "user_permissions", "parroquias")
    fieldsets = UserAdmin.fieldsets + (
        ("Parroquiapp", {"fields": ("rut", "parroquias", "debe_cambiar_clave", "es_demo")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Parroquiapp", {"fields": ("rut", "parroquias")}),
    )

    def has_delete_permission(self, request, obj=None):
        return False  # nada se borra: se desactiva
