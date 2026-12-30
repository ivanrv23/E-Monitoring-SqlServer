from datetime import datetime

from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

AZUL = "0436B5"

ENCABEZADOS = ["Estación", "Sector", "Coordenadas\nEste / Norte", "Elevación\n(m.s.n.m.)",
               "PGA\nEW\n(cm/s²)", "PGA\nNS\n(cm/s²)", "PGA\nUD\n(cm/s²)"]
ANCHOS = [0.95, 1.30, 1.10, 0.85, 0.60, 0.60, 0.60]   # pulgadas (total 6")

def obtener_acelerografos(idproyecto):
    """Acelerógrafos del proyecto, con el componente al que están asignados."""
    from services.security.apis.conexiones.connection import Connection

    sql = """
        SELECT a.nombre_acelerografo, MIN(c.nombre_componente),
               a.este_acelerografo, a.norte_acelerografo, a.elevacion_acelerografo
        FROM acelerografos a
        LEFT JOIN instrumentacion i ON i.id_equipo = a.id_acelerografo
             AND i.tipo_equipo = 'ACELEROGRAFO' AND i.estado_instrumentacion = 1
        LEFT JOIN componentes c ON c.id_componente = i.id_componente
        WHERE a.id_proyecto = ?
        GROUP BY a.nombre_acelerografo, a.este_acelerografo,
                 a.norte_acelerografo, a.elevacion_acelerografo
        ORDER BY a.nombre_acelerografo;
    """
    conn = None
    try:
        conn = Connection.connectionDB()
        cur = conn.cursor()
        cur.execute(sql, (idproyecto,))
        return [tuple(fila) for fila in cur.fetchall()]
    finally:
        if conn:
            conn.close()


def _sombrear(celda, color):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), color)
    celda._tc.get_or_add_tcPr().append(shd)


def _escribir(celda, texto, negrita=False, color=None):
    celda.text = texto
    celda.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    p = celda.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    run = p.runs[0]
    run.font.size = Pt(9)
    run.bold = negrita
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def agregar_tabla_aceleraciones(doc, idproyecto, pga=None, numero=1):
    """pga = {nombre_estacion: (EW, NS, UD)} en cm/s²."""
    equipos = obtener_acelerografos(idproyecto)
    pga = pga or {}
    titulo = doc.add_paragraph()
    titulo.paragraph_format.keep_with_next = True
    run = titulo.add_run(f"Tabla {numero} Aceleraciones registradas por estación")
    run.italic = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x5B, 0x86, 0xD6)

    tabla = doc.add_table(rows=1, cols=len(ENCABEZADOS))
    tabla.style = "Table Grid"
    tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla.autofit = False

    for celda, texto in zip(tabla.rows[0].cells, ENCABEZADOS):
        _escribir(celda, texto, negrita=True, color="FFFFFF")
        _sombrear(celda, AZUL)

    for estacion, sector, este, norte, elev in equipos:
        coord = f"{este} / {norte}" if este is not None and norte is not None else "—"
        valores = [str(estacion), sector or "—", coord,
                   "—" if elev is None else str(elev)]
        valores += [f"{v:.3f}" for v in pga[estacion]] if estacion in pga else ["—"] * 3
        for i, (celda, valor) in enumerate(zip(tabla.add_row().cells, valores)):
            _escribir(celda, valor, negrita=(i == 0))

    for columna, ancho in zip(tabla.columns, ANCHOS):
        columna.width = Inches(ancho)
    for fila in tabla.rows:
        for celda, ancho in zip(fila.cells, ANCHOS):
            celda.width = Inches(ancho)

    pie = doc.add_paragraph()
    run = pie.add_run(f"Generado: {datetime.now():%d/%m/%Y - %H:%M}")
    run.bold = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor.from_string(AZUL)