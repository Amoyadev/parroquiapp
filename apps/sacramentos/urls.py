from django.urls import path

from . import views, views_excel, views_filas, views_validar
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
    path("partida/<uuid:pk>/editar/", views.EditarView.as_view(), name="editar"),
    path("anadir/", views.AnadirView.as_view(), name="anadir"),
    path(
        "anadir/bautizo/",
        views.AnadirFormView.as_view(tipo=TipoSacramento.BAUTISMO),
        name="anadir_bautizo",
    ),
    path(
        "anadir/confirmacion/",
        views.AnadirFormView.as_view(tipo=TipoSacramento.CONFIRMACION),
        name="anadir_confirmacion",
    ),
    path(
        "anadir/matrimonio/",
        views.AnadirFormView.as_view(tipo=TipoSacramento.MATRIMONIO),
        name="anadir_matrimonio",
    ),
    path(
        "anadir/excel/",
        views_excel.SubirExcelView.as_view(tipo=TipoSacramento.BAUTISMO),
        name="anadir_excel",
    ),
    path(
        "anadir/excel/confirmacion/",
        views_excel.SubirExcelView.as_view(tipo=TipoSacramento.CONFIRMACION),
        name="anadir_excel_confirmacion",
    ),
    path(
        "anadir/excel/matrimonio/",
        views_excel.SubirExcelView.as_view(tipo=TipoSacramento.MATRIMONIO),
        name="anadir_excel_matrimonio",
    ),
    path(
        "anadir/excel/plantilla/",
        views_excel.PlantillaExcelView.as_view(tipo=TipoSacramento.BAUTISMO),
        name="anadir_excel_plantilla",
    ),
    path(
        "anadir/excel/plantilla/confirmacion/",
        views_excel.PlantillaExcelView.as_view(tipo=TipoSacramento.CONFIRMACION),
        name="anadir_excel_plantilla_confirmacion",
    ),
    path(
        "anadir/excel/plantilla/matrimonio/",
        views_excel.PlantillaExcelView.as_view(tipo=TipoSacramento.MATRIMONIO),
        name="anadir_excel_plantilla_matrimonio",
    ),
    path(
        "anadir/excel/<uuid:pk>/", views_excel.CargaExcelView.as_view(), name="anadir_excel_carga"
    ),
    path(
        "anadir/excel/<uuid:pk>/confirmar/",
        views_excel.ConfirmarExcelView.as_view(),
        name="anadir_excel_confirmar",
    ),
    path(
        "anadir/excel/<uuid:pk>/cancelar/",
        views_excel.CancelarExcelView.as_view(),
        name="anadir_excel_cancelar",
    ),
    path("anadir/fila/<uuid:pk>/", views_filas.FilaView.as_view(), name="fila"),
    path("anadir/fila/<uuid:pk>/editar/", views_filas.FilaEditarView.as_view(), name="fila_editar"),
    path("validar/", views_validar.ColaView.as_view(), name="validar"),
    path("validar/varios/", views_validar.ValidarVariosView.as_view(), name="validar_varios"),
    path("validar/<uuid:pk>/", views_validar.RevisarView.as_view(), name="revisar"),
    path(
        "validar/<uuid:pk>/confirmar/",
        views_validar.ConfirmarView.as_view(),
        name="validar_confirmar",
    ),
    path(
        "validar/<uuid:pk>/rechazar/",
        views_validar.RechazarView.as_view(),
        name="validar_rechazar",
    ),
]
