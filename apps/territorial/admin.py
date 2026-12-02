from django.contrib import admin

from .models import Diocesis, Parroquia


@admin.register(Diocesis)
class DiocesisAdmin(admin.ModelAdmin):
    list_display = ("nombre", "codigo")


@admin.register(Parroquia)
class ParroquiaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "codigo", "diocesis", "activa")
    list_filter = ("activa", "diocesis")
