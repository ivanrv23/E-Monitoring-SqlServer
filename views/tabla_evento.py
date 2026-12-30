import io
from datetime import datetime

from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

from views.tabla_aceleraciones import AZUL, _sombrear

EVENTO = {
    "fecha": datetime(2026, 11, 27, 14, 59, 42),
    "magnitud": 6.0,
    "profundidad_km": None,            # None -> se muestra [PROFUNDIDAD] en rojo
    "lat": -15.03,
    "lon": -71.66,
    "referencia": "37 km al SO de Espinar, Cusco; al oeste de Huayhuahuasi, Espinar, Cusco",
}

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

NIVELES = {
    "VERDE":    ("2CA02C", "000000"),
    "AMARILLO": ("FFFF00", "000000"),
    "NARANJA":  ("FFA500", "000000"),
    "ROJO":     ("FF0000", "FFFFFF"),
}
ORDEN = ["VERDE", "AMARILLO", "NARANJA", "ROJO"]


def _celda(celda, texto, negrita=False, color=None, alinear=WD_ALIGN_PARAGRAPH.CENTER, size=9):
    celda.text = texto
    celda.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    p = celda.paragraphs[0]
    p.alignment = alinear
    p.paragraph_format.space_after = Pt(0)
    run = p.runs[0]
    run.font.size = Pt(size)
    run.bold = negrita
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def _caption(parrafo, texto):
    parrafo.paragraph_format.keep_with_next = True
    run = parrafo.add_run(texto)
    run.italic = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x5B, 0x86, 0xD6)


def _generado(parrafo):
    run = parrafo.add_run(f"Generado: {datetime.now():%d/%m/%Y - %H:%M}")
    run.bold = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor.from_string(AZUL)


def _fecha_larga(f):
    return f"{DIAS[f.weekday()]} {f.day} de {MESES[f.month - 1]} del {f.year}"


def _epicentro_texto(lat, lon):
    return (f"{abs(lat):.2f}° {'S' if lat < 0 else 'N'}, "
            f"{abs(lon):.2f}° {'O' if lon < 0 else 'E'}")


# ── Tabla 2 ──
def _tabla_parametros(contenedor, evento):
    filas = [
        ("Fecha", _fecha_larga(evento["fecha"])),
        ("Hora local (UTC-5)", f"{evento['fecha']:%H:%M:%S}"),
        ("Magnitud", f"M {evento['magnitud']:g}"),
        ("Profundidad", None if evento.get("profundidad_km") is None
                        else f"{evento['profundidad_km']:g} km"),
        ("Epicentro", _epicentro_texto(evento["lat"], evento["lon"])),
        ("Referencia", evento["referencia"]),
    ]
    t = contenedor.add_table(rows=1, cols=2)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for celda, texto in zip(t.rows[0].cells, ("Parámetro", "Valor")):
        _celda(celda, texto, negrita=True, color="FFFFFF")
        _sombrear(celda, AZUL)
    for nombre, valor in filas:
        c1, c2 = t.add_row().cells
        _celda(c1, nombre, negrita=True, alinear=WD_ALIGN_PARAGRAPH.LEFT)
        if valor is None:
            _celda(c2, "[PROFUNDIDAD]", negrita=True, color="8B0000", alinear=WD_ALIGN_PARAGRAPH.LEFT)
        else:
            _celda(c2, valor, alinear=WD_ALIGN_PARAGRAPH.LEFT)
    for fila in t.rows:
        fila.cells[0].width = Inches(1.15)
        fila.cells[1].width = Inches(1.75)


# ── Ilustración 1 (recuadro vacío por ahora) ──
def _recuadro_vacio(contenedor, alto=2.3, ancho=3.2):
    t = contenedor.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    fila = t.rows[0]
    fila.height = Inches(alto)
    fila.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
    fila.cells[0].width = Inches(ancho)


# ── Tabla 3 (según los equipos configurados) ──
def sectores_de_configs(configs):
    """{componente: [instrumentos]} a partir del texto de 'equipo'.
    'TSF Tintaya | Botadero 70 – IP-TYA25-01' -> 'TSF Tintaya'."""
    sectores = {}
    for c in configs:
        componente = str(c["equipo"]).split(" – ")[0]   # quita el equipo
        sector = componente.split("|")[0].strip()       # quita el botadero/fase
        tipos = sectores.setdefault(sector, [])
        if c["instrumento"] not in tipos:
            tipos.append(c["instrumento"])
    return sectores


def _tabla_estado(doc, configs, alertas, numero):
    """alertas = {sector: [(tipo_instrumento, 'AMARILLO'|'NARANJA'|'ROJO'), ...]}"""
    alertas = alertas or {}
    _caption(doc.add_paragraph(), f"Tabla {numero} Resumen del estado de instrumentación")

    t = doc.add_table(rows=1, cols=4)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for celda, texto in zip(t.rows[0].cells,
                            ("Componente", "Estado", "Instrumentos\nalertados",
                             "Tipo de instrumento\nalertado")):
        _celda(celda, texto, negrita=True, color="FFFFFF")
        _sombrear(celda, AZUL)

    for sector in sectores_de_configs(configs):
        lista = alertas.get(sector, [])
        estado = max((n for _t, n in lista), key=ORDEN.index, default="VERDE")
        tipos = ", ".join(sorted({tp for tp, _n in lista})) or "—"
        fondo, texto_color = NIVELES[estado]
        c = t.add_row().cells
        _celda(c[0], sector, negrita=True, alinear=WD_ALIGN_PARAGRAPH.LEFT)
        _celda(c[1], estado, negrita=True, color=texto_color)
        _sombrear(c[1], fondo)
        _celda(c[2], str(len(lista)))
        _celda(c[3], tipos)

    for fila in t.rows:
        for celda, ancho in zip(fila.cells, (1.7, 1.2, 1.4, 1.7)):
            celda.width = Inches(ancho)
    _generado(doc.add_paragraph())


def agregar_tablas_evento(doc, configs, evento=None, alertas=None):
    evento = evento or EVENTO

    cont = doc.add_table(rows=1, cols=2)
    izq, der = cont.rows[0].cells
    izq.width, der.width = Inches(3.1), Inches(3.4)

    _caption(izq.paragraphs[0], "Tabla 2 Parámetros del evento")
    _tabla_parametros(izq, evento)
    _generado(izq.add_paragraph())

    _caption(der.paragraphs[0], "Ilustración 1 Ubicación del epicentro")
    _recuadro_vacio(der)
    _generado(der.add_paragraph())

    _tabla_estado(doc, configs, alertas, numero=3)