"""Modelo sacramental (spec §4.3). Herencia multitabla: Partida + una hija por sacramento."""

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models

from apps.auditoria.models import OperacionNoPermitida
from apps.core.models import MarcaDemo, ModeloBase, nuevo_uuid
from apps.core.rut import normalizar_rut, validador_rut
from apps.core.scoping import ParroquiaScopedQuerySet
from apps.core.texto import normalizar_nombre


class TipoSacramento(models.TextChoices):
    BAUTISMO = "BAUTISMO", "Bautismo"
    CONFIRMACION = "CONFIRMACION", "Confirmación"
    MATRIMONIO = "MATRIMONIO", "Matrimonio"


class Libro(ModeloBase, MarcaDemo):
    parroquia = models.ForeignKey(
        "territorial.Parroquia", on_delete=models.PROTECT, related_name="libros"
    )
    tipo_sacramento = models.CharField(max_length=15, choices=TipoSacramento.choices)
    numero = models.PositiveIntegerField()
    anio_inicio = models.PositiveSmallIntegerField(null=True, blank=True)
    anio_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    observaciones = models.TextField(blank=True)

    class Meta:
        verbose_name = "libro"
        verbose_name_plural = "libros"
        ordering = ["parroquia", "tipo_sacramento", "numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["parroquia", "tipo_sacramento", "numero"], name="libro_unico_por_parroquia"
            )
        ]
        indexes = [
            models.Index(fields=["parroquia", "tipo_sacramento"], name="libro_parr_tipo_idx")
        ]

    def __str__(self):
        return f"Libro {self.numero} de {self.get_tipo_sacramento_display().lower()}"


class Persona(ModeloBase, MarcaDemo):
    class Sexo(models.TextChoices):
        MASCULINO = "M", "Masculino"
        FEMENINO = "F", "Femenino"

    nombres = models.CharField(max_length=150)
    apellido_paterno = models.CharField(max_length=100, blank=True)
    apellido_materno = models.CharField(max_length=100, blank=True)
    rut = models.CharField(max_length=12, null=True, blank=True, validators=[validador_rut])
    fecha_nacimiento = models.DateField(null=True, blank=True)
    lugar_nacimiento = models.CharField(max_length=150, blank=True)
    sexo = models.CharField(max_length=1, choices=Sexo.choices, blank=True)
    nombre_normalizado = models.CharField(max_length=400, editable=False, db_index=False)

    class Meta:
        verbose_name = "persona"
        verbose_name_plural = "personas"
        ordering = ["apellido_paterno", "apellido_materno", "nombres"]
        indexes = [
            GinIndex(
                fields=["nombre_normalizado"],
                opclasses=["gin_trgm_ops"],
                name="persona_nombre_trgm_idx",
            ),
            models.Index(fields=["rut"], name="persona_rut_idx"),
        ]

    def __str__(self):
        return self.nombre_completo

    @property
    def nombre_completo(self):
        partes = [self.nombres, self.apellido_paterno, self.apellido_materno]
        return " ".join(p for p in partes if p)

    def save(self, *args, **kwargs):
        self.rut = normalizar_rut(self.rut) if self.rut else None
        self.nombre_normalizado = normalizar_nombre(self.nombre_completo)
        super().save(*args, **kwargs)


class Partida(ModeloBase, MarcaDemo):
    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "Borrador"
        VALIDADA = "VALIDADA", "Validada"
        ANULADA = "ANULADA", "Anulada"

    libro = models.ForeignKey(Libro, on_delete=models.PROTECT, related_name="partidas")
    tipo_sacramento = models.CharField(
        max_length=15, choices=TipoSacramento.choices, editable=False
    )
    folio = models.CharField(max_length=10, null=True, blank=True)  # no siempre consta en el libro
    numero_partida = models.PositiveIntegerField()
    fecha_sacramento = models.DateField()
    ministro = models.CharField(max_length=150, blank=True)
    persona = models.ForeignKey(Persona, on_delete=models.PROTECT, related_name="partidas")
    texto_transcrito = models.TextField(blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    # Quién validó la partida (el párroco) y cuándo; vacíos si nunca se validó en el sistema.
    validada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    validada_en = models.DateTimeField(null=True, blank=True)

    objects = ParroquiaScopedQuerySet.as_manager()

    class Meta:
        verbose_name = "partida"
        verbose_name_plural = "partidas"
        ordering = ["libro", "numero_partida"]
        permissions = [
            ("validar_partida", "Puede validar partidas"),
            ("emitir_certificado", "Puede imprimir/emitir certificados"),
        ]
        constraints = [
            # El número de partida es correlativo por libro; el folio puede faltar.
            models.UniqueConstraint(
                fields=["libro", "numero_partida"], name="partida_unica_por_libro"
            )
        ]
        indexes = [models.Index(fields=["fecha_sacramento"], name="partida_fecha_idx")]

    def __str__(self):
        return f"{self.libro} · partida {self.numero_partida}"

    #: Tipo que cada subclase fija en su propio ``save``.
    TIPO = None

    def save(self, *args, **kwargs):
        if self.TIPO:
            self.tipo_sacramento = self.TIPO
        super().save(*args, **kwargs)


class PartidaBautismo(Partida):
    TIPO = TipoSacramento.BAUTISMO

    fecha_nacimiento = models.DateField(null=True, blank=True)
    lugar_nacimiento = models.CharField(max_length=150, blank=True)
    nombre_padre = models.CharField(max_length=200, blank=True)
    nombre_madre = models.CharField(max_length=200, blank=True)

    objects = ParroquiaScopedQuerySet.as_manager()

    class Meta:
        verbose_name = "partida de bautismo"
        verbose_name_plural = "partidas de bautismo"


class PartidaConfirmacion(Partida):
    TIPO = TipoSacramento.CONFIRMACION

    obispo = models.CharField(max_length=150, blank=True)
    parroquia_bautismo_declarada = models.CharField(max_length=200, blank=True)

    objects = ParroquiaScopedQuerySet.as_manager()

    class Meta:
        verbose_name = "partida de confirmación"
        verbose_name_plural = "partidas de confirmación"


class PartidaMatrimonio(Partida):
    """``persona`` = contrayente_1, para que las búsquedas sean uniformes."""

    TIPO = TipoSacramento.MATRIMONIO

    contrayente_1 = models.ForeignKey(Persona, on_delete=models.PROTECT, related_name="+")
    contrayente_2 = models.ForeignKey(Persona, on_delete=models.PROTECT, related_name="+")

    objects = ParroquiaScopedQuerySet.as_manager()

    class Meta:
        verbose_name = "partida de matrimonio"
        verbose_name_plural = "partidas de matrimonio"

    def save(self, *args, **kwargs):
        if self.contrayente_1_id:
            self.persona_id = self.contrayente_1_id
        super().save(*args, **kwargs)


class Participante(ModeloBase):
    class Rol(models.TextChoices):
        PADRE = "PADRE", "Padre"
        MADRE = "MADRE", "Madre"
        PADRINO = "PADRINO", "Padrino"
        MADRINA = "MADRINA", "Madrina"
        TESTIGO = "TESTIGO", "Testigo"
        ABUELO_PATERNO = "ABUELO_PATERNO", "Abuelo paterno"
        ABUELA_PATERNA = "ABUELA_PATERNA", "Abuela paterna"
        ABUELO_MATERNO = "ABUELO_MATERNO", "Abuelo materno"
        ABUELA_MATERNA = "ABUELA_MATERNA", "Abuela materna"

    partida = models.ForeignKey(Partida, on_delete=models.CASCADE, related_name="participantes")
    persona = models.ForeignKey(
        Persona, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    nombre_texto = models.CharField(max_length=200)
    rol = models.CharField(max_length=20, choices=Rol.choices)

    class Meta:
        verbose_name = "participante"
        verbose_name_plural = "participantes"

    def __str__(self):
        return f"{self.get_rol_display()}: {self.nombre_texto}"


class NotaMarginal(ModeloBase):
    class Tipo(models.TextChoices):
        CONFIRMACION = "CONFIRMACION", "Confirmación"
        MATRIMONIO = "MATRIMONIO", "Matrimonio"
        NULIDAD = "NULIDAD", "Nulidad"
        RECTIFICACION = "RECTIFICACION", "Rectificación"
        OTRA = "OTRA", "Otra"

    partida = models.ForeignKey(Partida, on_delete=models.CASCADE, related_name="notas")
    fecha = models.DateField(null=True, blank=True)
    texto = models.TextField()
    tipo = models.CharField(max_length=15, choices=Tipo.choices)
    partida_relacionada = models.ForeignKey(
        Partida, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "nota marginal"
        verbose_name_plural = "notas marginales"
        ordering = ["fecha"]

    def __str__(self):
        return f"{self.get_tipo_display()} {self.fecha or ''}"


class CargaMasiva(models.Model):
    """Una planilla Excel subida: se revisa (vista previa) y recién entonces se aplica.

    Mientras está pendiente guarda las filas leídas; al aplicarse o cancelarse se vacían
    (los datos personales ya quedaron en las partidas, o se descartan).
    """

    class Estado(models.TextChoices):
        PREVISUALIZADA = "PREVISUALIZADA", "Pendiente de confirmar"
        APLICADA = "APLICADA", "Aplicada"
        CANCELADA = "CANCELADA", "Cancelada"

    id = models.UUIDField(primary_key=True, default=nuevo_uuid, editable=False)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    parroquia = models.ForeignKey(
        "territorial.Parroquia", on_delete=models.PROTECT, related_name="cargas"
    )
    tipo_sacramento = models.CharField(
        max_length=15, choices=TipoSacramento.choices, default=TipoSacramento.BAUTISMO
    )
    libro_numero = models.PositiveIntegerField()
    nombre_archivo = models.CharField(max_length=150)
    sha256 = models.CharField(max_length=64)
    estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.PREVISUALIZADA)
    filas = models.JSONField(default=list)
    errores = models.JSONField(default=list)
    resumen = models.JSONField(default=dict)
    creado_en = models.DateTimeField(auto_now_add=True)
    aplicada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "carga masiva"
        verbose_name_plural = "cargas masivas"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"Carga {self.nombre_archivo} ({self.get_estado_display()})"


class _CambioQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise OperacionNoPermitida("El historial de cambios no admite actualizaciones.")

    def delete(self):
        raise OperacionNoPermitida("El historial de cambios no admite borrado.")


class CambioPartida(models.Model):
    """Corrección hecha a una partida: quién, cuándo y qué valía antes (solo se agrega)."""

    id = models.UUIDField(primary_key=True, default=nuevo_uuid, editable=False)
    partida = models.ForeignKey(Partida, on_delete=models.PROTECT, related_name="cambios")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    cambios = models.JSONField()  # {"Campo": ["antes", "después"]}

    objects = _CambioQuerySet.as_manager()

    class Meta:
        verbose_name = "cambio de partida"
        verbose_name_plural = "cambios de partida"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"Cambio de {self.creado_en:%d-%m-%Y %H:%M}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise OperacionNoPermitida("El historial de cambios no admite actualizaciones.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise OperacionNoPermitida("El historial de cambios no admite borrado.")
