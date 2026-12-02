"""Búsqueda y ficha de partidas (Sprint 3)."""

from types import SimpleNamespace

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.utils.cache import patch_vary_headers
from django.views import View
from django.views.generic import TemplateView

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import busquedas_recientes, registrar
from apps.certificados.constantes import MOTIVOS
from apps.core.estadisticas import resumen_por_tipo
from apps.core.mixins import PermisoAuditadoMixin
from apps.core.respuestas import no_encontrada, prohibida
from apps.core.rut import formatear_rut

from .acceso import partida_visible
from .busqueda import ORDEN, POR_PAGINA, buscar, interpretar_termino, ultimos_registros
from .forms import BusquedaForm
from .forms_anadir import FORMULARIOS
from .forms_editar import FORMULARIOS_EDICION
from .models import Participante, Partida, TipoSacramento
from .permisos import puede_editar
from .registro import actualizar_partida, registrar_partida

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
    CAMPOS_BUSQUEDA = (
        "q", "parroquia", "presbitero", "libro", "partida", "padres", "padrino", "testigo",
        "fecha_desde", "fecha_hasta"
    )  # fmt: skip

    def get(self, request):
        meta = META[self.tipo]
        form = BusquedaForm(request.GET or None, usuario=request.user, tipo=self.tipo)
        contexto = {
            "form": form,
            "tipo": self.tipo,
            "meta": meta,
            "nav_activo": meta["nav"],
            "limite_alcanzado": False,
            "puede_editar": request.user.has_perm("sacramentos.change_partida"),
        }

        if any(k in request.GET for k in self.CAMPOS_BUSQUEDA) and form.is_valid():
            limite = settings.LIMITE_BUSQUEDAS_POR_MINUTO
            if busquedas_recientes(request.user) >= limite:
                contexto["limite_alcanzado"] = True
                return self._responder(request, contexto, status=429)
            datos = form.cleaned_data
            orden = request.GET.get("orden", "")
            if orden.lstrip("-") not in ORDEN:
                orden = ""
            resultados = buscar(
                request.user,
                self.tipo,
                datos["q"],
                parroquia=datos["parroquia"],
                fecha_desde=datos["fecha_desde"],
                fecha_hasta=datos["fecha_hasta"],
                presbitero=datos["presbitero"],
                libro=datos["libro"],
                partida=datos["partida"],
                padres=datos.get("padres", ""),
                padrino=datos.get("padrino", ""),
                testigo=datos.get("testigo", ""),
                orden=orden,
            )
            paginador = Paginator(resultados, POR_PAGINA)
            pagina = paginador.get_page(request.GET.get("page"))
            registrar(
                EventoAuditoria.Tipo.BUSQUEDA,
                request,
                objeto_tipo=self.tipo,
                detalle={
                    "termino": datos["q"],
                    "modo": interpretar_termino(datos["q"])[0] if datos["q"] else "filtros",
                    "parroquia": datos["parroquia"].codigo if datos["parroquia"] else "",
                    "presbitero": datos["presbitero"],
                    "libro": datos["libro"],
                    "partida": datos["partida"],
                    "padres": datos.get("padres", ""),
                    "padrino": datos.get("padrino", ""),
                    "testigo": datos.get("testigo", ""),
                    "fecha_desde": str(datos["fecha_desde"] or ""),
                    "fecha_hasta": str(datos["fecha_hasta"] or ""),
                    "resultados": paginador.count,
                    "pagina": pagina.number,
                },
            )
            _resumir_filas(pagina)
            parametros = request.GET.copy()
            parametros.pop("page", None)
            sin_orden = parametros.copy()
            sin_orden.pop("orden", None)
            contexto.update(
                ejecutada=True,
                pagina=pagina,
                total=paginador.count,
                qs=parametros.urlencode(),
                encabezados=_encabezados(sin_orden.urlencode(), orden),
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


def _nombres(participantes, *roles):
    return " y ".join(p.nombre_texto for p in participantes if p.rol in roles)


def _resumir_filas(pagina):
    """Textos de la tabla que salen de los participantes (ya cargados con prefetch)."""
    R = Participante.Rol
    for fila in pagina.object_list:
        participantes = list(fila.participantes.all())
        fila.padres_txt = " y ".join(
            n for n in (getattr(fila, "nombre_padre", ""), getattr(fila, "nombre_madre", "")) if n
        )
        fila.padrinos_txt = _nombres(participantes, R.PADRINO, R.MADRINA)
        fila.testigos_txt = _nombres(participantes, R.TESTIGO)


def _encabezados(qs_sin_orden, orden):
    """Enlaces de los encabezados de la tabla: alternan ascendente/descendente."""
    base = f"?{qs_sin_orden}&" if qs_sin_orden else "?"
    resultado = {}
    for columna in ORDEN:
        if orden == columna:
            siguiente, flecha = f"-{columna}", "▲"
        elif orden == f"-{columna}":
            siguiente, flecha = columna, "▼"
        else:
            siguiente, flecha = columna, ""
        resultado[columna] = {"url": f"{base}orden={siguiente}", "flecha": flecha}
    return resultado


GRUPOS_PARTICIPANTES = (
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


def contexto_ficha(request, partida):
    """Todo lo que se muestra de una partida (lo usan la ficha y la revisión del párroco)."""
    participantes = list(partida.participantes.all())
    grupos = [
        (etiqueta, [p for p in participantes if p.rol in roles])
        for etiqueta, roles in GRUPOS_PARTICIPANTES
        if any(p.rol in roles for p in participantes)
    ]
    if partida.tipo_sacramento == TipoSacramento.BAUTISMO and not any(
        etiqueta == "Padres" for etiqueta, _ in grupos
    ):
        # Respaldo: los padres también viven en la partida (nombre_padre / nombre_madre).
        nombres = [n for n in (partida.nombre_padre, partida.nombre_madre) if n]
        if nombres:
            grupos.insert(0, ("Padres", [SimpleNamespace(nombre_texto=n) for n in nombres]))
    visibles = Partida.objects.visibles_para(request.user).exclude(estado=Partida.Estado.ANULADA)
    notas = list(partida.notas.all())
    ids_relacionadas = [n.partida_relacionada_id for n in notas if n.partida_relacionada_id]
    meta = META[partida.tipo_sacramento]
    return {
        "partida": partida,
        "meta": meta,
        "nav_activo": meta["nav"],
        "grupos": grupos,
        "notas": notas,
        "relacionadas_visibles": set(
            visibles.filter(pk__in=ids_relacionadas).values_list("pk", flat=True)
        ),
        "otros": visibles.filter(persona=partida.persona)
        .exclude(pk=partida.pk)
        .select_related("libro"),
        "motivos": MOTIVOS,
        "puede_emitir": request.user.has_perm("sacramentos.emitir_certificado"),
        "puede_editar": puede_editar(request.user, partida),
        "exige_validacion": settings.CERTIFICADOS_EXIGEN_VALIDACION
        and partida.estado != Partida.Estado.VALIDADA,
        "puede_validar": request.user.has_perm("sacramentos.validar_partida")
        and partida.estado == Partida.Estado.BORRADOR,
        "historial": list(partida.cambios.select_related("usuario")[:10]),
    }


class FichaView(LoginRequiredMixin, PermisoAuditadoMixin, View):
    permission_required = "sacramentos.view_partida"

    def get(self, request, pk):
        partida = partida_visible(request, pk)
        if partida is None:
            return no_encontrada(request)
        registrar(
            EventoAuditoria.Tipo.VER_FICHA,
            request,
            objeto_tipo="Partida",
            objeto_id=partida.pk,
            detalle={"sacramento": partida.tipo_sacramento},
        )
        return render(request, "sacramentos/ficha.html", contexto_ficha(request, partida))


class AnadirView(LoginRequiredMixin, PermisoAuditadoMixin, TemplateView):
    """Inicio de "Añadir": tres opciones, su recuento y los últimos registros de cada tipo."""

    permission_required = "sacramentos.add_partida"
    template_name = "sacramentos/anadir.html"
    ULTIMOS = 10

    OPCIONES = (
        (TipoSacramento.BAUTISMO, "anadir_bautizo", "bi-droplet", "Bautizos"),
        (TipoSacramento.CONFIRMACION, "anadir_confirmacion", "bi-fire", "Confirmaciones"),
        (TipoSacramento.MATRIMONIO, "anadir_matrimonio", "bi-heart", "Matrimonios"),
    )

    def get_context_data(self, **kwargs):
        usuario = self.request.user
        resumen = resumen_por_tipo(usuario)
        tarjetas, tablas = [], []
        for tipo, url, icono, titulo in self.OPCIONES:
            tarjetas.append({"url": url, "icono": icono, "titulo": titulo, **resumen[tipo]})
            filas = list(ultimos_registros(usuario, tipo, self.ULTIMOS))
            for fila in filas:
                fila.editable = puede_editar(usuario, fila)
            tablas.append(
                {"tipo": tipo, "titulo": titulo, "filas": filas, "buscar": META[tipo]["nav"]}
            )
        return super().get_context_data(
            nav_activo="anadir", tarjetas=tarjetas, tablas=tablas, **kwargs
        )


class AnadirFormView(LoginRequiredMixin, PermisoAuditadoMixin, View):
    """Formulario para registrar una partida (una por una)."""

    tipo = None

    def get_permission_required(self):
        clase = {
            TipoSacramento.BAUTISMO: "partidabautismo",
            TipoSacramento.CONFIRMACION: "partidaconfirmacion",
            TipoSacramento.MATRIMONIO: "partidamatrimonio",
        }[self.tipo]
        return ("sacramentos.add_partida", f"sacramentos.add_{clase}")

    def _mostrar(self, request, form, status=200):
        return render(
            request,
            "sacramentos/anadir_formulario.html",
            {"form": form, "tipo": self.tipo, "nav_activo": "anadir"},
            status=status,
        )

    def get(self, request):
        return self._mostrar(request, FORMULARIOS[self.tipo](usuario=request.user))

    def post(self, request):
        form = FORMULARIOS[self.tipo](request.POST, usuario=request.user)
        if form.sin_parroquia or not form.is_valid():
            return self._mostrar(request, form)
        partida = registrar_partida(self.tipo, form.cleaned_data, request.user, request)
        messages.success(
            request,
            "El registro se guardó como borrador: el párroco lo validará. "
            "Puede revisarlo aquí abajo o añadir otro desde el botón «Añadir».",
        )
        return redirect("ficha", pk=partida.pk)


class EditarView(LoginRequiredMixin, PermisoAuditadoMixin, View):
    """Corrige una partida: todo salvo el RUT, la parroquia y el libro."""

    permission_required = "sacramentos.view_partida"

    def _preparar(self, request, pk):
        partida = partida_visible(request, pk)
        if partida is None:
            return None, no_encontrada(request)
        if not puede_editar(request.user, partida):
            registrar(
                EventoAuditoria.Tipo.ACCESO_DENEGADO,
                request,
                objeto_tipo="Partida",
                objeto_id=partida.pk,
                detalle={"accion": "editar"},
            )
            return None, prohibida(request)
        return partida, None

    def _mostrar(self, request, partida, form):
        persona = partida.persona
        if partida.tipo_sacramento == TipoSacramento.MATRIMONIO:
            ruts = [
                ("RUT del primer contrayente", partida.contrayente_1.rut),
                ("RUT del segundo contrayente", partida.contrayente_2.rut),
            ]
        else:
            ruts = [("RUT", persona.rut)]
        fijos = [
            ("Parroquia", partida.libro.parroquia.nombre),
            ("Libro", partida.libro.numero),
            *[(et, formatear_rut(r) if r else "No registrado") for et, r in ruts],
        ]
        comparte_persona = (
            partida.tipo_sacramento != TipoSacramento.MATRIMONIO
            and Partida.objects.filter(persona=persona).exclude(pk=partida.pk).exists()
        )
        return render(
            request,
            "sacramentos/anadir_formulario.html",
            {
                "form": form,
                "partida": partida,
                "modo_edicion": True,
                "fijos": fijos,
                "comparte_persona": comparte_persona,
                "nav_activo": META[partida.tipo_sacramento]["nav"],
            },
        )

    def get(self, request, pk):
        partida, error = self._preparar(request, pk)
        if error:
            return error
        form = FORMULARIOS_EDICION[partida.tipo_sacramento](instance=partida, usuario=request.user)
        return self._mostrar(request, partida, form)

    def post(self, request, pk):
        partida, error = self._preparar(request, pk)
        if error:
            return error
        form = FORMULARIOS_EDICION[partida.tipo_sacramento](
            request.POST, instance=partida, usuario=request.user
        )
        if not form.is_valid():
            return self._mostrar(request, partida, form)
        cambios = actualizar_partida(partida, form.cleaned_data, request.user, request)
        if not cambios:
            messages.info(request, "No hubo cambios que guardar.")
        else:
            messages.success(request, "Los cambios se guardaron y quedaron en el historial.")
            if "Estado" in cambios:
                messages.warning(
                    request,
                    "La partida estaba validada: vuelve a quedar sin validar "
                    "hasta que el párroco la revise.",
                )
        return redirect("ficha", pk=partida.pk)
