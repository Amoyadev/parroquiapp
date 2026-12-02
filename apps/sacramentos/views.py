"""Búsqueda y ficha de partidas (Sprint 3)."""

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils.cache import patch_vary_headers
from django.views import View

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import busquedas_recientes, registrar
from apps.certificados.constantes import MOTIVOS
from apps.core.mixins import PermisoAuditadoMixin
from apps.core.respuestas import no_encontrada

from .acceso import partida_visible
from .busqueda import POR_PAGINA, buscar, interpretar_termino
from .forms import BusquedaForm
from .models import Participante, Partida, TipoSacramento

# Textos y nombre de URL por sacramento.
META = {
    TipoSacramento.BAUTISMO: {
        "nav": "bautizos",
        "titulo": "Bautizos",
        "sujeto": "Bautizado",
        "fecha": "Bautizado",
        "sacramento": "Bautismo",
    },
    TipoSacramento.CONFIRMACION: {
        "nav": "confirmacion",
        "titulo": "Confirmación",
        "sujeto": "Confirmado",
        "fecha": "Confirmado",
        "sacramento": "Confirmación",
    },
    TipoSacramento.MATRIMONIO: {
        "nav": "matrimonio",
        "titulo": "Matrimonio",
        "sujeto": "Contrayentes",
        "fecha": "Casados",
        "sacramento": "Matrimonio",
    },
}


class BuscarView(LoginRequiredMixin, PermisoAuditadoMixin, View):
    """Buscador único por sacramento; responde con el panel parcial si viene de HTMX."""

    permission_required = "sacramentos.view_partida"
    tipo = None

    def get(self, request):
        meta = META[self.tipo]
        form = BusquedaForm(request.GET or None, usuario=request.user)
        contexto = {
            "form": form,
            "tipo": self.tipo,
            "meta": meta,
            "nav_activo": meta["nav"],
            "limite_alcanzado": False,
        }

        if "q" in request.GET and form.is_valid():
            limite = settings.LIMITE_BUSQUEDAS_POR_MINUTO
            if busquedas_recientes(request.user) >= limite:
                contexto["limite_alcanzado"] = True
                respuesta = self._responder(request, contexto, status=429)
                return respuesta
            datos = form.cleaned_data
            resultados = buscar(
                request.user,
                self.tipo,
                datos["q"],
                parroquia=datos["parroquia"],
                anio_desde=datos["anio_desde"],
                anio_hasta=datos["anio_hasta"],
            )
            paginador = Paginator(resultados, POR_PAGINA)
            pagina = paginador.get_page(request.GET.get("page"))
            registrar(
                EventoAuditoria.Tipo.BUSQUEDA,
                request,
                objeto_tipo=self.tipo,
                detalle={
                    "termino": datos["q"],
                    "modo": interpretar_termino(datos["q"])[0],
                    "parroquia": datos["parroquia"].codigo if datos["parroquia"] else "",
                    "anio_desde": datos["anio_desde"],
                    "anio_hasta": datos["anio_hasta"],
                    "resultados": paginador.count,
                    "pagina": pagina.number,
                },
            )
            parametros = request.GET.copy()
            parametros.pop("page", None)
            contexto.update(
                ejecutada=True,
                pagina=pagina,
                total=paginador.count,
                qs=parametros.urlencode(),
            )
        return self._responder(request, contexto)

    def _responder(self, request, contexto, status=200):
        es_htmx = request.headers.get("HX-Request") == "true"
        if es_htmx:
            # HTMX no muestra las respuestas 4xx; el aviso (p. ej. límite de búsquedas)
            # debe llegar con 200 para que se vea en el panel.
            status = 200
        plantilla = "sacramentos/_panel.html" if es_htmx else "sacramentos/buscar.html"
        respuesta = render(request, plantilla, contexto, status=status)
        patch_vary_headers(respuesta, ["HX-Request"])
        return respuesta


class FichaView(LoginRequiredMixin, PermisoAuditadoMixin, View):
    permission_required = "sacramentos.view_partida"

    GRUPOS = (
        ("Padres", (Participante.Rol.PADRE, Participante.Rol.MADRE)),
        ("Padrinos", (Participante.Rol.PADRINO, Participante.Rol.MADRINA)),
        ("Testigos", (Participante.Rol.TESTIGO,)),
        (
            "Abuelos",
            (
                Participante.Rol.ABUELO_PATERNO,
                Participante.Rol.ABUELA_PATERNA,
                Participante.Rol.ABUELO_MATERNO,
                Participante.Rol.ABUELA_MATERNA,
            ),
        ),
    )

    def get(self, request, pk):
        partida = partida_visible(request, pk)
        if partida is None:
            return no_encontrada(request)

        participantes = list(partida.participantes.all())
        grupos = []
        for etiqueta, roles in self.GRUPOS:
            nombres = [p for p in participantes if p.rol in roles]
            if nombres:
                grupos.append((etiqueta, nombres))

        visibles = Partida.objects.visibles_para(request.user).exclude(
            estado=Partida.Estado.ANULADA
        )
        notas = list(partida.notas.all())
        ids_relacionadas = [n.partida_relacionada_id for n in notas if n.partida_relacionada_id]
        relacionadas_visibles = set(
            visibles.filter(pk__in=ids_relacionadas).values_list("pk", flat=True)
        )
        otros = (
            visibles.filter(persona=partida.persona).exclude(pk=partida.pk).select_related("libro")
        )

        registrar(
            EventoAuditoria.Tipo.VER_FICHA,
            request,
            objeto_tipo="Partida",
            objeto_id=partida.pk,
            detalle={"sacramento": partida.tipo_sacramento},
        )
        meta = META[partida.tipo_sacramento]
        return render(
            request,
            "sacramentos/ficha.html",
            {
                "partida": partida,
                "meta": meta,
                "nav_activo": meta["nav"],
                "grupos": grupos,
                "notas": notas,
                "relacionadas_visibles": relacionadas_visibles,
                "otros": otros,
                "motivos": MOTIVOS,
                "puede_emitir": request.user.has_perm("sacramentos.emitir_certificado"),
            },
        )
