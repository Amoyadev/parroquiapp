"""Planillas Excel (.xlsx) para la carga masiva de bautizos.

El archivo lo sube una persona, así que se trata como no confiable:
- solo .xlsx (nada de .xlsm/.xls/.csv), tamaño y número de filas acotados;
- se revisa el contenido del ZIP antes de abrirlo (bombas de descompresión, macros);
- ``defusedxml`` está instalado, y openpyxl lo usa solo para leer XML (sin entidades externas);
- se lee solo el valor de las celdas (``data_only``): las fórmulas nunca se ejecutan;
- el texto se limpia de caracteres de control; nada se interpreta como HTML.
"""

import io
import zipfile
from datetime import date, datetime

from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.core.rut import normalizar_rut, validar_rut
from apps.core.texto import limpiar_texto, normalizar_nombre

from .importacion import ErrorFila, construir_fila, separar_nombre, separar_pareja
from .importacion_otros import FilaConfirmacion, FilaMatrimonio
from .models import TipoSacramento

MAX_BYTES = 2 * 1024 * 1024
MAX_FILAS = 2000
MAX_DESCOMPRIMIDO = 30 * 1024 * 1024
MAX_ENTRADAS_ZIP = 300
ANIO_MINIMO = 1500

ENCABEZADOS = (
    "N.º",
    "Folio",
    "Fecha de Bautismo",
    "Nombre del Bautizado",
    "RUT",
    "Fecha de nacimiento",
    "Lugar de nacimiento",
    "Padres",
    "Padrinos",
    "Sacerdote",
)
ENCABEZADOS_CONFIRMACION = (
    "N.º",
    "Folio",
    "Fecha de Confirmación",
    "Nombre del Confirmado",
    "RUT",
    "Obispo",
    "Parroquia de bautismo",
    "Padrinos",
    "Sacerdote",
)
ENCABEZADOS_MATRIMONIO = (
    "N.º",
    "Folio",
    "Fecha de Matrimonio",
    "Contrayente 1",
    "RUT contrayente 1",
    "Contrayente 2",
    "RUT contrayente 2",
    "Testigos",
    "Sacerdote",
)
ENCABEZADOS_POR_TIPO = {
    TipoSacramento.BAUTISMO: ENCABEZADOS,
    TipoSacramento.CONFIRMACION: ENCABEZADOS_CONFIRMACION,
    TipoSacramento.MATRIMONIO: ENCABEZADOS_MATRIMONIO,
}
# (máximo de caracteres) por campo de texto, igual que en los modelos.
LARGOS = {
    "folio": 10,
    "lugar": 150,
    "sacerdote": 150,
    "nombres": 150,
    "apellido": 100,
    "persona": 200,
}


class ArchivoInvalido(ValueError):
    """El archivo no se puede aceptar (el mensaje se muestra tal cual al usuario)."""


def validar_archivo(archivo):
    """Revisa el archivo subido y devuelve su contenido. Lanza ArchivoInvalido."""
    nombre = (getattr(archivo, "name", "") or "").lower()
    if not nombre.endswith(".xlsx"):
        raise ArchivoInvalido("El archivo debe ser una planilla de Excel con extensión .xlsx.")
    datos = archivo.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise ArchivoInvalido("El archivo pesa más de 2 MB. Divídalo en planillas más chicas.")
    if not datos.startswith(b"PK") or not zipfile.is_zipfile(io.BytesIO(datos)):
        raise ArchivoInvalido("El archivo no es una planilla de Excel válida. Guárdela como .xlsx.")
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as zf:
            entradas = zf.infolist()
            nombres = {e.filename for e in entradas}
            if (
                len(entradas) > MAX_ENTRADAS_ZIP
                or sum(e.file_size for e in entradas) > MAX_DESCOMPRIMIDO
            ):
                raise ArchivoInvalido(
                    "La planilla es demasiado compleja. Use la plantilla sin agregarle contenido."
                )
            if any(n.startswith("xl/vbaProject") for n in nombres):
                raise ArchivoInvalido("La planilla contiene macros, que no se permiten.")
            if "xl/workbook.xml" not in nombres:
                raise ArchivoInvalido("El archivo no parece una planilla de Excel.")
    except zipfile.BadZipFile as error:
        raise ArchivoInvalido("El archivo está dañado o no es una planilla de Excel.") from error
    return datos


def _vacia(valor):
    if valor is None:
        return True
    return isinstance(valor, str) and not limpiar_texto(valor)


def leer_filas(datos, tipo=TipoSacramento.BAUTISMO):
    """[(n.º de fila en Excel, [valores])] sin las filas vacías. Valida el encabezado."""
    encabezados = ENCABEZADOS_POR_TIPO[tipo]
    try:
        libro = load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
    except Exception as error:  # noqa: BLE001  # archivo no confiable: cualquier fallo es "ilegible"
        raise ArchivoInvalido(
            "No se pudo leer la planilla. Revise que sea un .xlsx sin daños."
        ) from error
    try:
        filas = libro.worksheets[0].iter_rows(min_row=1, max_col=len(encabezados), values_only=True)
        encabezado = next(filas, None)
        _validar_encabezado(encabezado, encabezados)
        resultado = []
        for n, valores in enumerate(filas, start=2):
            valores = list(valores) + [None] * (len(encabezados) - len(valores))
            if all(_vacia(v) for v in valores):
                continue
            resultado.append((n, valores))
            if len(resultado) > MAX_FILAS:
                raise ArchivoInvalido(
                    f"La planilla tiene más de {MAX_FILAS} filas. Divídala en varias."
                )
        return resultado
    except ArchivoInvalido:
        raise
    except Exception as error:  # noqa: BLE001
        raise ArchivoInvalido(
            "No se pudo leer la planilla. Revise que sea un .xlsx sin daños."
        ) from error
    finally:
        libro.close()


def _validar_encabezado(encabezado, encabezados):
    if not encabezado:
        raise ArchivoInvalido("La planilla está vacía.")
    leidos = [normalizar_nombre(c) for c in encabezado] + [""] * len(encabezados)
    esperados = [normalizar_nombre(c) for c in encabezados]
    # La primera columna (N.º) se escribe de muchas formas: N°, Nº, N.º, Número…
    ok = leidos[0].startswith("n") and leidos[1 : len(esperados)] == esperados[1:]
    if not ok:
        raise ArchivoInvalido(
            "Los títulos de las columnas no coinciden con la plantilla. "
            "Descargue la plantilla y copie sus datos en ella sin cambiar la primera fila."
        )


def _texto(valor):
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return limpiar_texto(valor)


def _fecha(valor, nombre, obligatoria=False):
    if _vacia(valor):
        if obligatoria:
            raise ErrorFila(f"falta {nombre}")
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        for formato in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(limpiar_texto(valor), formato).date()  # noqa: DTZ007
            except ValueError:
                continue
    raise ErrorFila(f"{nombre} no es una fecha válida (use dd/mm/aaaa)")


def _largo(valor, campo, etiqueta):
    if len(valor) > LARGOS[campo]:
        raise ErrorFila(f"{etiqueta} es demasiado largo (máximo {LARGOS[campo]} caracteres)")


def fila_desde_excel(n, v):
    """Convierte una fila de Excel en FilaBautismo. Lanza ErrorFila con un motivo claro."""
    numero, folio, fecha_b, nombre, rut, fecha_n, lugar, padres, padrinos, sacerdote = v
    fecha = _fecha(fecha_b, "la fecha de bautismo", obligatoria=True)
    nacimiento = _fecha(fecha_n, "la fecha de nacimiento")
    if fecha > timezone.localdate() or fecha.year < ANIO_MINIMO:
        raise ErrorFila("la fecha de bautismo no puede ser futura ni anterior al año 1500")
    if nacimiento and nacimiento > fecha:
        raise ErrorFila("la fecha de nacimiento es posterior a la de bautismo")
    fila = construir_fila(
        n,
        _texto(numero),
        fecha.strftime("%d/%m/%Y"),
        _texto(nombre),
        _texto(padres),
        _texto(padrinos),
        _texto(sacerdote),
    )
    if not 1 <= fila.numero <= 999999:
        raise ErrorFila("el número de partida debe estar entre 1 y 999999")
    rut = _texto(rut)
    if rut:
        if not validar_rut(rut):
            raise ErrorFila("el RUT no es válido (revise el dígito verificador)")
        fila.rut = normalizar_rut(rut)
    fila.folio, fila.lugar_nacimiento, fila.fecha_nacimiento = (
        _texto(folio),
        _texto(lugar),
        nacimiento,
    )
    _largo(fila.folio, "folio", "el folio")
    _largo(fila.lugar_nacimiento, "lugar", "el lugar de nacimiento")
    _largo(fila.sacerdote, "sacerdote", "el nombre del sacerdote")
    _largo(fila.nombres, "nombres", "el nombre")
    _largo(fila.apellido_paterno, "apellido", "el apellido")
    _largo(fila.apellido_materno, "apellido", "el apellido")
    for persona in (*fila.padres, *fila.padrinos):
        _largo(persona, "persona", "el nombre de un padre/madre/padrino")
    return fila


def _comun(n, valor_numero, fecha_valor, etiqueta_fecha):
    """Número de partida y fecha, validados igual en los tres sacramentos."""
    fecha = _fecha(fecha_valor, etiqueta_fecha, obligatoria=True)
    if fecha > timezone.localdate() or fecha.year < ANIO_MINIMO:
        raise ErrorFila("la fecha no puede ser futura ni anterior al año 1500")
    try:
        numero = int(_texto(valor_numero))
    except ValueError:
        raise ErrorFila("número de partida inválido") from None
    if not 1 <= numero <= 999999:
        raise ErrorFila("el número de partida debe estar entre 1 y 999999")
    return numero, fecha


def _rut(valor):
    rut = _texto(valor)
    if not rut:
        return ""
    if not validar_rut(rut):
        raise ErrorFila("el RUT no es válido (revise el dígito verificador)")
    return normalizar_rut(rut)


def _nombre_obligatorio(valor, etiqueta, adv):
    nombres, paterno, materno, aviso = separar_nombre(_texto(valor))
    if not nombres:
        raise ErrorFila(f"falta el nombre de {etiqueta}")
    for apellido in (paterno, materno):
        _largo(apellido, "apellido", "el apellido")
    _largo(nombres, "nombres", "el nombre")
    if aviso:
        adv.append(aviso)
    return nombres, paterno, materno


def _pareja(valor, etiqueta, adv):
    texto = _texto(valor)
    if not texto:
        return []
    nombres, aviso = separar_pareja(texto)
    if aviso:
        adv.append(f"{etiqueta}: {aviso}")
    for n in nombres:
        _largo(n, "persona", f"el nombre de {etiqueta}")
    return nombres


def fila_confirmacion_desde_excel(n, v):
    numero, folio, fecha_c, nombre, rut, obispo, parroquia_b, padrinos, sacerdote = v
    adv = []
    numero, fecha = _comun(n, numero, fecha_c, "la fecha de confirmación")
    nombres, paterno, materno = _nombre_obligatorio(nombre, "la persona confirmada", adv)
    fila = FilaConfirmacion(
        linea=n,
        numero=numero,
        fecha=fecha,
        nombres=nombres,
        apellido_paterno=paterno,
        apellido_materno=materno,
        rut=_rut(rut),
        folio=_texto(folio),
        obispo=_texto(obispo),
        parroquia_bautismo=_texto(parroquia_b),
        padrinos=_pareja(padrinos, "padrinos", adv),
        sacerdote=_texto(sacerdote),
        texto_original=" | ".join(_texto(x) for x in v),
        advertencias=adv,
    )
    _largo(fila.folio, "folio", "el folio")
    _largo(fila.obispo, "sacerdote", "el nombre del obispo")
    _largo(fila.sacerdote, "sacerdote", "el nombre del sacerdote")
    _largo(fila.parroquia_bautismo, "persona", "la parroquia de bautismo")
    if not fila.sacerdote:
        adv.append("sin sacerdote")
    return fila


def fila_matrimonio_desde_excel(n, v):
    numero, folio, fecha_m, c1, rut1, c2, rut2, testigos, sacerdote = v
    adv = []
    numero, fecha = _comun(n, numero, fecha_m, "la fecha de matrimonio")
    n1 = _nombre_obligatorio(c1, "el primer contrayente", adv)
    n2 = _nombre_obligatorio(c2, "el segundo contrayente", adv)
    r1, r2 = _rut(rut1), _rut(rut2)
    if r1 and r1 == r2:
        raise ErrorFila("los dos contrayentes tienen el mismo RUT")
    fila = FilaMatrimonio(
        linea=n,
        numero=numero,
        fecha=fecha,
        c1_nombres=n1[0],
        c1_apellido_paterno=n1[1],
        c1_apellido_materno=n1[2],
        c1_rut=r1,
        c2_nombres=n2[0],
        c2_apellido_paterno=n2[1],
        c2_apellido_materno=n2[2],
        c2_rut=r2,
        folio=_texto(folio),
        testigos=_pareja(testigos, "testigos", adv),
        sacerdote=_texto(sacerdote),
        texto_original=" | ".join(_texto(x) for x in v),
        advertencias=adv,
    )
    _largo(fila.folio, "folio", "el folio")
    _largo(fila.sacerdote, "sacerdote", "el nombre del sacerdote")
    if not fila.sacerdote:
        adv.append("sin sacerdote")
    return fila


PARSERS = {
    TipoSacramento.BAUTISMO: fila_desde_excel,
    TipoSacramento.CONFIRMACION: fila_confirmacion_desde_excel,
    TipoSacramento.MATRIMONIO: fila_matrimonio_desde_excel,
}


def analizar_excel(datos, tipo=TipoSacramento.BAUTISMO):
    """(filas válidas, errores [(fila de Excel, motivo)]). Una partida repetida es error."""
    parser = PARSERS[tipo]
    filas, errores, vistos = [], [], set()
    for n, valores in leer_filas(datos, tipo):
        try:
            fila = parser(n, valores)
        except ErrorFila as error:
            errores.append((n, str(error)))
            continue
        if fila.numero in vistos:
            errores.append((n, f"la partida N° {fila.numero} está repetida en la planilla"))
            continue
        vistos.add(fila.numero)
        filas.append(fila)
    return filas, errores


# --- plantilla descargable -------------------------------------------------------------------

_INSTRUCCIONES_COMUNES = (
    "2. No cambie los títulos de la primera fila ni el orden de las columnas.",
    "6. Las fechas se escriben como dd/mm/aaaa. Ej.: 05/01/1929.",
    "7. El libro y la parroquia se eligen en la pantalla al subir el archivo, no en la planilla.",
)  # fmt: skip

_INSTRUCCIONES = {
    TipoSacramento.BAUTISMO: (
        "Cómo completar esta planilla de bautizos",
        "",
        "1. Escriba una fila por cada bautizo, en la hoja «Bautizos», debajo de los títulos.",
        _INSTRUCCIONES_COMUNES[0],
        "3. Obligatorios: N.º (número de partida), Fecha de Bautismo y Nombre del Bautizado.",
        "4. Nombre del Bautizado: nombres seguidos de los dos apellidos. Ej.: Juan Carlos Soto Valdés.",  # noqa: E501
        "5. Padres y Padrinos: los dos nombres separados por la letra «y». Ej.: Manuel Soto y Rosa Valdés.",  # noqa: E501
        _INSTRUCCIONES_COMUNES[1],
        _INSTRUCCIONES_COMUNES[2],
        "8. Folio, RUT, fecha y lugar de nacimiento son opcionales: déjelos en blanco si no los tiene.",  # noqa: E501
        "",
        "Ejemplo de una fila:",
        "N.º: 1 · Folio: 45 · Fecha de Bautismo: 05/01/1929 · Nombre del Bautizado: Juan Carlos Soto Valdés",  # noqa: E501
        "Padres: Manuel Soto y Rosa Valdés · Padrinos: Pedro Rojas y Elena Silva · Sacerdote: Pbro. Luis Araya",  # noqa: E501
    ),
    TipoSacramento.CONFIRMACION: (
        "Cómo completar esta planilla de confirmaciones",
        "",
        "1. Escriba una fila por cada confirmación, en la hoja «Confirmaciones», debajo de los títulos.",  # noqa: E501
        _INSTRUCCIONES_COMUNES[0],
        "3. Obligatorios: N.º (número de partida), Fecha de Confirmación y Nombre del Confirmado.",
        "4. Nombre del Confirmado: nombres seguidos de los dos apellidos. Ej.: Ana María Pérez Soto.",  # noqa: E501
        "5. Padrinos: los dos nombres separados por la letra «y». Ej.: Luis Soto y Carmen Díaz.",
        _INSTRUCCIONES_COMUNES[1],
        _INSTRUCCIONES_COMUNES[2],
        "8. Folio, RUT, obispo, parroquia de bautismo, padrinos y sacerdote son opcionales.",
        "",
        "Ejemplo de una fila:",
        "N.º: 1 · Fecha de Confirmación: 20/05/1975 · Nombre del Confirmado: Ana María Pérez Soto",
        "Obispo: Mons. Carlos Gómez · Padrinos: Luis Soto y Carmen Díaz · Sacerdote: Pbro. Luis Araya",  # noqa: E501
    ),
    TipoSacramento.MATRIMONIO: (
        "Cómo completar esta planilla de matrimonios",
        "",
        "1. Escriba una fila por cada matrimonio, en la hoja «Matrimonios», debajo de los títulos.",
        _INSTRUCCIONES_COMUNES[0],
        "3. Obligatorios: N.º (número de partida), Fecha de Matrimonio y los dos contrayentes.",
        "4. Cada contrayente: nombres seguidos de los dos apellidos. Ej.: Pedro Rojas Mena.",
        "5. Testigos: los dos nombres separados por la letra «y». Ej.: José Díaz y Ana Muñoz.",
        _INSTRUCCIONES_COMUNES[1],
        _INSTRUCCIONES_COMUNES[2],
        "8. Folio, RUT de cada contrayente, testigos y sacerdote son opcionales.",
        "",
        "Ejemplo de una fila:",
        "N.º: 1 · Fecha de Matrimonio: 02/11/1985 · Contrayente 1: Pedro Rojas Mena · Contrayente 2: Carmen Valdés Silva",  # noqa: E501
        "Testigos: José Díaz y Ana Muñoz · Sacerdote: Pbro. Luis Araya",
    ),
}
_HOJAS = {
    TipoSacramento.BAUTISMO: "Bautizos",
    TipoSacramento.CONFIRMACION: "Confirmaciones",
    TipoSacramento.MATRIMONIO: "Matrimonios",
}
_ANCHOS = {
    TipoSacramento.BAUTISMO: (8, 9, 16, 34, 14, 16, 22, 34, 34, 22),
    TipoSacramento.CONFIRMACION: (8, 9, 18, 34, 14, 26, 26, 34, 22),
    TipoSacramento.MATRIMONIO: (8, 9, 18, 32, 16, 32, 16, 34, 22),
}
_COLUMNAS_FECHA = {
    TipoSacramento.BAUTISMO: (3, 6),
    TipoSacramento.CONFIRMACION: (3,),
    TipoSacramento.MATRIMONIO: (3,),
}


def generar_plantilla(tipo=TipoSacramento.BAUTISMO):
    """Bytes de un .xlsx con los títulos, formato de fecha y una hoja de instrucciones."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = _HOJAS[tipo]
    relleno = PatternFill("solid", fgColor="7A1F2B")
    for columna, titulo in enumerate(ENCABEZADOS_POR_TIPO[tipo], start=1):
        celda = hoja.cell(row=1, column=columna, value=titulo)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = relleno
        celda.alignment = Alignment(wrap_text=True, vertical="center")
    for columna, ancho in enumerate(_ANCHOS[tipo], start=1):
        hoja.column_dimensions[get_column_letter(columna)].width = ancho
    hoja.freeze_panes = "A2"
    for fila in range(2, MAX_FILAS + 2):
        for columna in _COLUMNAS_FECHA[tipo]:
            hoja.cell(row=fila, column=columna).number_format = "dd/mm/yyyy"

    ayuda = libro.create_sheet("Instrucciones")
    ayuda.column_dimensions["A"].width = 110
    for fila, linea in enumerate(_INSTRUCCIONES[tipo], start=1):
        celda = ayuda.cell(row=fila, column=1, value=linea)
        if fila == 1:
            celda.font = Font(bold=True, size=14)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
