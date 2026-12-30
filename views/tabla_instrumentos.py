import math

"""Una hoja por instrumento: título, texto y tabla resumen."""
from datetime import date, datetime, timedelta

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.shared import Inches, Pt, RGBColor

from views.tabla_aceleraciones import AZUL, _escribir, _sombrear
from views.tabla_evento import EVENTO, NIVELES


FMT = "%Y-%m-%d %H:%M:%S"
CUERDA, MANUAL = "Piezómetros Cuerda Vibrante", "Piezómetros Casagrande"
TIPO_PIEZO = {CUERDA: "Cuerda vibrante", MANUAL: "Casagrande"}

# modulo: (encabezados, anchos en pulgadas, nombre para el texto)
FORMATOS = {
    "DESPLAZAMIENTO": (["Componente", "Código Instrumento", "Desplazamiento", "ALERTA"],
                       [2.2, 1.5, 1.4, 0.9], "desplazamiento"),
    "VELOCIDAD": (["Componente", "Código Instrumento", "Velocidad (cm/día)", "ALERTA"],
                  [2.2, 1.5, 1.4, 0.9], "velocidad de prismas"),
    "INCLINOMETROS": (["Componente", "Código Interno", "Prof.", "Velocidad Resultante", "ALERTA"],
                      [1.9, 1.2, 0.7, 1.4, 0.8], "inclinómetros"),
    "PIEZOMETROS": (["Componente", "Código Instrumento", "Tipo", "Variación (m/día)", "ALERTA"],
                    [1.75, 1.35, 1.0, 1.1, 0.8], "piezómetros"),
    "TDR": (["Componente", "Código Interno", "Prof.", "Impedancia", "ALERTA"],
            [1.9, 1.2, 0.7, 1.4, 0.8], "TDR"),
    "CELDAS": (["Componente", "Código Instrumento", "Asentamiento post-evento",
                "Velocidad (mm/día)", "ALERTA"],
               [1.55, 1.1, 1.3, 1.25, 0.8], "celdas de asentamiento"),
}


# ───────────── equipos y lecturas ─────────────
def _componente(arbol, modulo, idc):
    """(nombre, item_del_arbol, {grupo: item}) de un componente."""
    from services.reportes.automatico.arbol_fantasma import GRUPOS
    tree = arbol._arbol(modulo)
    for i in range(tree.topLevelItemCount()):
        top = tree.topLevelItem(i)
        if top.text(2) == idc:
            hijos = {top.child(j).text(0): top.child(j) for j in range(top.childCount())}
            return top.text(0), top, {g: hijos[g] for g in GRUPOS[modulo] if g in hijos}
    return "", None, {}


def _lista(arbol, modulo, top, grupo):
    """Marca solo un grupo del componente y devuelve la 'lista' que usan los proveedores."""
    from PySide6.QtCore import Qt
    from services.reportes.automatico.arbol_fantasma import _clase, _todos
    tree = arbol._arbol(modulo)
    for i in range(tree.topLevelItemCount()):
        for item in _todos(tree.topLevelItem(i)):
            item.setCheckState(0, Qt.Unchecked)
    for item in [top, grupo] + [grupo.child(k) for k in range(grupo.childCount())]:
        item.setCheckState(0, Qt.Checked)
    return _clase(modulo).obtener_todos_elementos_marcados(tree)


def _series(k, columna):
    """{codigo: [(fecha, valor)]} ordenado. Columna 1 = código, columna 2 = fecha."""
    from utils.common.metodosGenerales import MetodosGenerales
    series = {}
    for fila in (k or {}).get("datos", []):
        fecha = fila[2]
        if isinstance(fecha, str):
            fecha = MetodosGenerales._parsear_fecha_segura(fecha)
        if not isinstance(fecha, date) or fila[columna] is None:
            continue
        if not isinstance(fecha, datetime):
            fecha = datetime(fecha.year, fecha.month, fecha.day)
        series.setdefault(str(fila[1]), []).append((fecha, float(fila[columna])))
    for s in series.values():
        s.sort()
    return series

def _velocidad_por_dia(serie):
    """Cambio entre la última lectura y la anterior de al menos 24 h antes."""
    fecha, valor = serie[-1]
    for f0, v0 in reversed(serie):
        dias = (fecha - f0).total_seconds() / 86400
        if dias >= 1:
            return (valor - v0) / dias
    return None


def _post_evento(serie):
    """Última lectura menos la última lectura anterior al sismo."""
    antes = [v for f, v in serie if f < EVENTO["fecha"]]
    if not antes or serie[-1][0] < EVENTO["fecha"]:
        return None
    return serie[-1][1] - antes[-1]


def _leer(idproyecto, modulo, c, lista, grupo):
    """{codigo: [columnas de valores ya formateadas]}"""
    from modules.empresa.softwareconfiguracion import SoftwareConfiguracion
    from services.reportes.automatico import proveedores as pr
    from services.reportes.automatico.catalogo_graficas import unidades_para

    cfg = SoftwareConfiguracion.obtenerDataSoftware()
    fin = datetime.now()
    ini = fin - timedelta(days=c["rango"]) if c["rango"] else datetime(2000, 1, 1)
    ini = min(ini, EVENTO["fecha"] - timedelta(days=7))
    p = {"id_proyecto": idproyecto, "modulo": modulo, "id_componente": c["id_componente"],
         "tipo": c["calculo"], "unidad": c["unidad_valor"], "pluviometro": False,
         "fecha_inicio": ini.strftime(FMT), "fecha_fin": fin.strftime(FMT)}

    if modulo == "DESPLAZAMIENTO":
        p["unidad"] = 100   # cm
        series = _series(pr.datos_desplazamiento(p, lista, cfg), 5)
        return {cod: [f"{s[-1][1]:.2f} cm"] for cod, s in series.items()}

    if modulo == "VELOCIDAD":
        p["unidad"] = next(
            (v for n, v in unidades_para(modulo, c["calculo"])
             if n.lower().replace("í", "i").startswith("cm/d")), c["unidad_valor"])
        series = _series(pr.datos_velocidad(p, lista, cfg), 5)
        return {cod: [f"{s[-1][1]:+.3f} cm/día"] for cod, s in series.items()}

    if modulo == "PIEZOMETROS":
        p["tipo"] = c["calculo"] if c["calculo"] in ("NI", "NA") else "NA"
        p["unidad"] = 1     # m
        k = pr.datos_piezometros(p, lista, cfg)
        res = {}
        for cod, s in (_series(k, k["valor"]) if k else {}).items():
            v = _velocidad_por_dia(s)
            res[cod] = [TIPO_PIEZO[grupo], "—" if v is None else f"{v:+.4f} m/día"]
        return res

    if modulo == "CELDAS":
        p["unidad"] = 1000  # mm
        datos = {}
        for tipo in ("AA", "VI"):   # asentamiento acumulado y velocidad
            p["tipo"] = tipo
            k = pr.datos_celdas(p, lista, cfg)
            datos[tipo] = _series(k, k["ubic"]) if k else {}
        res = {}
        for cod in set(datos["AA"]) | set(datos["VI"]):
            d = _post_evento(datos["AA"][cod]) if cod in datos["AA"] else None
            v = datos["VI"][cod][-1][1] if cod in datos["VI"] else None
            res[cod] = ["—" if d is None else f"{d:+.1f} mm",
                        "—" if v is None else f"{v:+.3f} mm/día"]
        return res

    if modulo == "INCLINOMETROS":   # falta conocer el formato: se muestra en consola
        k = pr.datos_inclinometros(p, lista, cfg)
        if k:
            print("[Incli]", c["equipo"], p["tipo"], repr(k["datos"])[:1500])
    if modulo == "TDR":             # falta conocer el formato: se muestra en consola
        k = pr.datos_tdr(p, lista, cfg)
        if k:
            print("[TDR]", c["equipo"], p["tipo"], repr(k["datos"])[:1500])
    return {}

def _filas_incli(idproyecto, arbol, items):
    """[componente, código, profundidad, velocidad resultante máxima]"""
    from services.reportes.automatico.graficas_extra import _leer as leer_incli
    filas = {}
    for c in items:
        idc, _, equipo = str(c.get("id_componente") or "").partition("|")
        nombre, codigos = arbol.listar_equipos("INCLINOMETROS", idc)
        for cod in ([equipo] if equipo else codigos):
            prof, vel = "—", "—"
            try:
                # de uno en uno: el controlador solo devuelve el primer inclinómetro
                lista, _n = arbol.lista_para(
                    {"modulo": "INCLINOMETROS", "id_componente": f"{idc}|{cod}"})
                lecturas = leer_incli({"id_proyecto": idproyecto}, lista) if lista else {}
                fechas = sorted(lecturas)
                previas = [f for f in fechas[:-1]
                           if (fechas[-1] - f).total_seconds() >= 86400]
                print("[Incli]", cod, "lecturas:", len(fechas))
                if previas:
                    f0, f1 = previas[-1], fechas[-1]
                    dias = (f1 - f0).total_seconds() / 86400
                    z, v = max(
                        ((z, math.hypot(a - lecturas[f0][z][0], b - lecturas[f0][z][1]) / dias)
                         for z, (a, b) in lecturas[f1].items() if z in lecturas[f0]),
                        key=lambda x: x[1])
                    prof, vel = f"{z:.1f} m", f"{v:.3f} mm/día"
            except Exception as e:
                print(f"[Instrumentos] INCLINOMETROS {cod}: {e}")
            filas[(nombre, cod)] = [nombre, cod, prof, vel]
    return list(filas.values())

def _filas(idproyecto, arbol, modulo, items):
    if modulo == "INCLINOMETROS":
        return _filas_incli(idproyecto, arbol, items)
    """[[componente, codigo, ...valores]] sin repetir equipos."""
    filas = {}
    for c in items:
        idc, _, equipo = str(c.get("id_componente") or "").partition("|")
        nombre, top, grupos = _componente(arbol, modulo, idc)
        for grupo, nodo in grupos.items():
            codigos = [nodo.child(k).text(0) for k in range(nodo.childCount())]
            if equipo:
                codigos = [x for x in codigos if x == equipo]
            if not codigos:
                continue
            try:
                valores = _leer(idproyecto, modulo, c, _lista(arbol, modulo, top, nodo), grupo)
            except Exception as e:
                print(f"[Instrumentos] {modulo} {nombre}: {e}")
                valores = {}
            vacio = ["—"] * (len(FORMATOS[modulo][0]) - 3)
            if modulo == "PIEZOMETROS":
                vacio[0] = TIPO_PIEZO[grupo]
            for cod in codigos:
                filas.setdefault((nombre, grupo, cod), [nombre, cod] + valores.get(cod, vacio))
    return list(filas.values())

# ───────────── documento ─────────────
def _tabla(doc, encabezados, anchos, filas, alertas):
    tabla = doc.add_table(rows=1, cols=len(encabezados))
    tabla.style = "Table Grid"
    tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla.autofit = False

    cabecera = tabla.rows[0]
    cabecera._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for celda, texto in zip(cabecera.cells, encabezados):
        _escribir(celda, texto, negrita=True, color="FFFFFF")
        _sombrear(celda, AZUL)

    for fila in filas:
        alerta = alertas.get(fila[1])
        celdas = tabla.add_row().cells
        for i, (celda, texto) in enumerate(zip(celdas, fila)):
            _escribir(celda, texto, negrita=(i == 1))
        celdas[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
        fondo, color = NIVELES.get(alerta, (None, None))
        _escribir(celdas[-1], alerta or "—", negrita=True, color=color)
        if fondo:
            _sombrear(celdas[-1], fondo)

    for columna, ancho in zip(tabla.columns, anchos):
        columna.width = Inches(ancho)
    for fila in tabla.rows:
        for celda, ancho in zip(fila.cells, anchos):
            celda.width = Inches(ancho)


def _prismas(idproyecto, arbol, grupos):
    """Une desplazamiento y velocidad en una sola tabla; cada columna solo si se configuró."""
    modulos = [m for m in grupos if m in ("DESPLAZAMIENTO", "VELOCIDAD")]
    unidos = {}
    for n, modulo in enumerate(modulos):
        for nombre, codigo, *valores in _filas(idproyecto, arbol, modulo, grupos[modulo]):
            unidos.setdefault((nombre, codigo), {})[modulo] = valores[0]
    filas = [[nombre, codigo] + [v.get(m, "—") for m in modulos]
             for (nombre, codigo), v in unidos.items()]
    nombres = {"DESPLAZAMIENTO": "Desplazamiento (cm)", "VELOCIDAD": "Velocidad (cm/día)"}
    encabezados = ["Componente", "Código Instrumento"] + [nombres[m] for m in modulos] + ["ALERTA"]
    anchos = [2.2, 1.5] + [1.3] * len(modulos) + [0.9]
    return encabezados, anchos, filas


def agregar_secciones_instrumentos(doc, idproyecto, configs, arbol, alertas=None, numero=4):
    """alertas = {modulo: {codigo: 'VERDE'|'AMARILLO'|'NARANJA'|'ROJO'}}  (Prismas: clave 'PRISMAS')"""
    alertas = alertas or {}
    grupos = {}
    for c in configs:
        if c["seccion"] == "tablas" and (c["instrumento"] in FORMATOS):
            grupos.setdefault(c["instrumento"], []).append(c)

    secciones = {}     # conserva el orden de selección
    for modulo in grupos:
        if modulo in ("DESPLAZAMIENTO", "VELOCIDAD"):
            secciones.setdefault("PRISMAS", ("Prismas", "prismas"))
        else:
            secciones[modulo] = (grupos[modulo][0]["grupo"], FORMATOS[modulo][2])

    for clave, (titulo_texto, nombre) in secciones.items():
        if clave == "PRISMAS":
            encabezados, anchos, filas = _prismas(idproyecto, arbol, grupos)
        else:
            encabezados, anchos, _ = FORMATOS[clave]
            filas = _filas(idproyecto, arbol, clave, grupos[clave])

        doc.add_page_break()
        titulo = doc.add_heading(titulo_texto, level=1)
        titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        texto = doc.add_paragraph(
            f"En la Tabla {numero} se presenta el resumen de {nombre} por componente, "
            "con el código de cada instrumento, los valores registrados y su nivel de alerta.")
        texto.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        texto.paragraph_format.space_after = Pt(18)

        caption = doc.add_paragraph()
        caption.paragraph_format.keep_with_next = True
        run = caption.add_run(f"Tabla {numero} Resumen de {nombre}")
        run.italic = True
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x5B, 0x86, 0xD6)

        _tabla(doc, encabezados, anchos, filas, alertas.get(clave, {}))

        run = doc.add_paragraph().add_run(f"Generado: {datetime.now():%d/%m/%Y - %H:%M}")
        run.bold = True
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor.from_string(AZUL)
        numero += 1