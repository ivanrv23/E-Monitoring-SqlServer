import traceback
from utils.common.metodosGenerales import MetodosGenerales
from services.reportes.automatico.catalogo_graficas import (
    ANGULOS, FACTORES_VELOCIDAD, etiquetas, tiempo_idx)

FMT = "%Y-%m-%d %H:%M:%S"
COL_CUERDA = {"NF": 8, "NI": 9, "NA": 10, "PB": 7, "FP": 5, "TP": 6, "PP": 13}
COL_MANUAL = {"NF": 5, "NI": 6, "NA": 7, "PP": 10}


# ───────────────────────── utilidades ─────────────────────────
def _txt(f, fin=False):
    dt = MetodosGenerales._parsear_fecha_segura(f)
    if dt is None:
        return None
    if fin and dt.hour == dt.minute == dt.second == 0:
        dt = dt.replace(hour=23, minute=59, second=59)
    return dt.strftime(FMT)


def _ultimo_mes(fin):
    fin = _txt(fin, True)
    return MetodosGenerales.obtenerFechasRangoUnyear(fin, 30), fin


def _rango(p, fn):
    if p.get("fecha_inicio") and p.get("fecha_fin"):
        return p["fecha_inicio"], p["fecha_fin"]
    return fn(p["id_proyecto"])


def _rango_prismas(idp):
    from controllers.UmbralController import UmbralController
    r = UmbralController.crtObtenerFechaMinMax(idp)
    if r and r[1]:
        return _ultimo_mes(r[1])
    ini, fin = MetodosGenerales.obtenerRangoFechas(30)
    return ini, fin


def _rango_celdas(idp):
    from controllers.CeldaController import CeldaController
    _, fmax = CeldaController.ctrlObtenerFechasRango(idp)
    return _ultimo_mes(fmax)


def _rango_cuerda(idp):
    from controllers.PiezometroController import PiezometroController
    _, fmax = PiezometroController.ctrlObtenerFechasRangoPiezometrosCuerda(idp)
    return _ultimo_mes(fmax)


def _rango_manual(idp):
    from controllers.PiezometroController import PiezometroController
    _, fmax = PiezometroController.ctrlObtenerFechasRangoPiezometrosManual(idp)
    return _ultimo_mes(fmax)


def _equipos(lista, tipolista):
    res = []
    for region, instrumentos in lista.items():
        for tipo, lista_equipos in instrumentos.items():
            if tipo[0] == tipolista:
                res.append((region, lista_equipos))
    return res


def _equipos_cotas(lista, tipolista):
    equipos, cotas = [], []
    for region, instrumentos in lista.items():
        for tipo, lista_equipos in instrumentos.items():
            if tipo[0] == tipolista:
                for eq, ct in lista_equipos.items():
                    equipos.append((region, eq))
                    cotas.append((eq, ct))
    return equipos, cotas


def _pluvio(p, lista, fi, ff):
    if not p.get("pluviometro", True):
        return None
    from controllers.PluviometroController import PluviometroController
    marcados = _equipos(lista, "Pluviómetros")
    if len(marcados) == 1:
        return PluviometroController.ctrlObtenerPluviometros(p["id_proyecto"], marcados, fi, ff) or None
    return None


# ───────────────────────── DESPLAZAMIENTO ─────────────────────────
def datos_desplazamiento(p, lista, cfg):
    from controllers.DesplazamientoController import DesplazamientoController
    prismas = _equipos(lista, "Prismas")
    if not prismas:
        return None
    fi, ff = _rango(p, _rango_prismas)
    unidad = 1 if p["tipo"] in ANGULOS else p["unidad"]
    datos = DesplazamientoController.ctrlDatosPrismasMarcados(
        p["id_proyecto"], prismas, fi, ff, p["tipo"], unidad, cfg[16], "SPRO", 0)
    if not datos:
        return None
    return {"datos": datos, "fi": fi, "ff": ff, "unidad": unidad, "pluvio": _pluvio(p, lista, fi, ff)}


def graf_desplazamiento(w, p, k, cfg):
    from utils.shared.graficaDesplazamientoVelocidad import procesar_grafica
    idx, labelx = tiempo_idx("DESPLAZAMIENTO", p["tiempo"])
    titulo, labely = etiquetas("DESPLAZAMIENTO", p["tipo"], k["unidad"])
    args = (w, None, k["datos"], 1, idx, 5, labelx, labely, p["tipo"], k["unidad"], p["tiempo"],
            titulo, p["id_proyecto"], "DESPLAZAMIENTO", k["pluvio"], None, None)
    procesar_grafica(*args, k["fi"], k["ff"]) if cfg[16] == 0 else procesar_grafica(*args)


def umb_desplazamiento(w, p, k):
    _umbrales_prismas(w, p, k["unidad"])


# ───────────────────────── VELOCIDAD ─────────────────────────
def datos_velocidad(p, lista, cfg):
    from controllers.VelocidadController import VelocidadController
    prismas = _equipos(lista, "Prismas")
    if not prismas:
        return None
    fi, ff = _rango(p, _rango_prismas)
    factor = FACTORES_VELOCIDAD[p["unidad"]]
    datos = VelocidadController.ctrlDatosPrismasMarcados(
        p["id_proyecto"], prismas, fi, ff, p["tipo"], factor, cfg[15], cfg[16], "SPRO", 0)
    if not datos:
        return None
    return {"datos": datos, "fi": fi, "ff": ff, "unidad": factor, "pluvio": _pluvio(p, lista, fi, ff)}


def graf_velocidad(w, p, k, cfg):
    from utils.shared.graficaDesplazamientoVelocidad import procesar_grafica
    idx, labelx = tiempo_idx("VELOCIDAD", p["tiempo"])
    titulo, labely = etiquetas("VELOCIDAD", p["tipo"], p["unidad"])
    args = (w, None, k["datos"], 1, idx, 5, labelx, labely, p["tipo"], k["unidad"], p["tiempo"],
            titulo, p["id_proyecto"], "VELOCIDAD", k["pluvio"], None, None)
    procesar_grafica(*args, k["fi"], k["ff"]) if cfg[16] == 0 else procesar_grafica(*args)


def umb_velocidad(w, p, k):
    _umbrales_prismas(w, p, k["unidad"])


def _umbrales_prismas(w, p, unidad):
    from controllers.UmbralController import UmbralController
    from utils.shared.graficarUmbrales import GraficarUmbrales
    idcomp = int(p["id_componente"])
    cands = UmbralController.ctrlResolverUmbralesPrismas(p["id_proyecto"], [idcomp], p["tipo"])
    if not cands:
        return
    # preferir: componente exacto y gráfica específica; luego TODOS(0)/ALL
    cands = sorted(cands, key=lambda c: (int(c[0]) == idcomp, c[1] != 'ALL'), reverse=True)
    comp, tipo_u = cands[0][0], cands[0][1]
    umbrales = UmbralController.ctrlObtenerUmbralesAjustes(p["id_proyecto"], comp, tipo_u, 'PRISMAS')
    if umbrales:
        GraficarUmbrales.draw_on_widget(w, umbrales, unidad)


# ───────────────────────── CELDAS ─────────────────────────
def datos_celdas(p, lista, cfg):
    from controllers.CeldaController import CeldaController as C
    celdas, cotas = _equipos_cotas(lista, "Celdas de Asentamiento")
    if not celdas:
        return None
    fi, ff = _rango(p, _rango_celdas)
    idp, tipo, un, filt = p["id_proyecto"], p["tipo"], p["unidad"], cfg[16]
    if tipo not in ("VI", "AC", "AI", "AA", "AF", "AT"):
        return None
    if tipo == "VI":
        datos = C.ctrlCalcularVelocidadMes(idp, celdas, fi, ff, filt)
        pos = {1: 8, 100: 9, 1000: 10} if cfg[19] == 0 else {1: 5, 100: 6, 1000: 7}
        ubic = pos[un]
    else:
        ubic = 5
        datos = {
            "AC": lambda: C.ctrlObtenerAsentamientoCota(idp, celdas, fi, ff, filt),
            "AI": lambda: C.ctrlCalcularAsentamientoIncremental(idp, celdas, fi, ff, filt, un),
            "AA": lambda: C.ctrlObtenerAsentamientoAcumulado(idp, celdas, fi, ff, filt, un),
            "AF": lambda: C.ctrlObtenerAsentamientoFrecuencia(idp, celdas, fi, ff, filt),
            "AT": lambda: C.ctrlObtenerAsentamientoTemperatura(idp, celdas, fi, ff, filt),
        }[tipo]()
    if not datos:
        return None
    return {"datos": datos, "cotas": cotas, "ubic": ubic, "fi": fi, "ff": ff,
            "unidad": un, "pluvio": _pluvio(p, lista, fi, ff)}


def graf_celdas(w, p, k, cfg):
    from utils.shared.graficaDesplazamientoVelocidad import procesar_grafica_piezometros
    idx, labelx = tiempo_idx("CELDAS", p["tiempo"])
    titulo, labely = etiquetas("CELDAS", p["tipo"], k["unidad"])
    args = (w, None, k["datos"], k["cotas"], 1, idx, k["ubic"], 6, 7, labelx, labely, p["tipo"],
            k["unidad"], p["tiempo"], titulo, p["id_proyecto"], "CELDAS", k["pluvio"], None, None)
    procesar_grafica_piezometros(*args, k["fi"], k["ff"]) if cfg[16] == 0 else procesar_grafica_piezometros(*args)


def umb_celdas(w, p, k):
    unim = k["unidad"] if p["tipo"] in ("VI", "AI", "AA") else 1
    _umbrales_instrumentacion(w, p, "CELDA", unim)


# ───────────────────────── PIEZÓMETROS ─────────────────────────
def datos_piezometros(p, lista, cfg):
    from controllers.PiezometroController import PiezometroController as P
    idp, tipo, un, filt = p["id_proyecto"], p["tipo"], p["unidad"], cfg[16]
    cuerda, cotas = _equipos_cotas(lista, "Piezómetros Cuerda Vibrante")
    if cuerda:
        if tipo not in COL_CUERDA:
            return None
        fi, ff = _rango(p, _rango_cuerda)
        datos = P.ctrlCalcularPiezometrosCuerda(idp, cuerda, fi, ff, filt, un)
        valor, fund, sup, eq = COL_CUERDA[tipo], 11, 12, "PIEZOMETROCUERDA"
    else:
        manual, cotas = _equipos_cotas(lista, "Piezómetros Casagrande")
        if not manual or tipo not in COL_MANUAL:
            return None
        fi, ff = _rango(p, _rango_manual)
        datos = P.ctrlCalcularPiezometrosCasaGrande(idp, manual, fi, ff, filt, un)
        valor, fund, sup, eq = COL_MANUAL[tipo], 8, 9, "PIEZOMETROMANUAL"
    if not datos:
        return None
    return {"datos": datos, "cotas": cotas, "valor": valor, "fund": fund, "sup": sup,
            "tipo_equipo": eq, "frecuencia": datos[0][-1], "fi": fi, "ff": ff,
            "unidad": un, "pluvio": _pluvio(p, lista, fi, ff)}


def graf_piezometros(w, p, k, cfg):
    from utils.shared.graficaDesplazamientoVelocidad import procesar_grafica_piezometros
    idx, labelx = tiempo_idx("PIEZOMETROS", p["tiempo"])
    titulo, labely = etiquetas("PIEZOMETROS", p["tipo"], k["unidad"], k["frecuencia"])
    args = (w, None, k["datos"], k["cotas"], 1, idx, k["valor"], k["fund"], k["sup"], labelx, labely,
            p["tipo"], k["unidad"], p["tiempo"], titulo, p["id_proyecto"], "PIEZOMETROS",
            k["pluvio"], None, None)
    procesar_grafica_piezometros(*args, k["fi"], k["ff"]) if cfg[16] == 0 else procesar_grafica_piezometros(*args)


def umb_piezometros(w, p, k):
    unim = k["unidad"] if p["tipo"] in ("NI", "NA") else 1
    _umbrales_instrumentacion(w, p, k["tipo_equipo"], unim)


def _umbrales_instrumentacion(w, p, tipo_equipo, unimedida):
    from controllers.UmbralController import UmbralController
    from utils.shared.graficarUmbrales import GraficarUmbrales
    umbrales = UmbralController.ctrlObtenerUmbralesInstrumentacion(
        p["id_proyecto"], p["id_componente"], p["tipo"], tipo_equipo)
    if umbrales:
        GraficarUmbrales.draw_on_widget(w, umbrales, unimedida, 'y', 'color')

# ───────────────────── helpers nuevos (umbrales por equipo) ─────────────────────
_UNI_ACEL = {"G": "g", "MS2": "m/s²", "GAL": "cm/s²", "MG": "mg"}
_UNI_LONG = {1: "m", 100: "cm", 1000: "mm"}


def _umbrales_equipo(widgets, p, tipo_vista, tipo_db, unimedida, idequipo, eje, estilo, **kw):
    """Igual que las vistas: primero umbral personalizado del equipo; si no hay, el general."""
    from controllers.UmbralController import UmbralController
    from utils.shared.graficarUmbrales import GraficarUmbrales
    from utils.generic.graficarumbralespersonalizados import graficarUmbralesPersonalizado
    if idequipo:
        try:
            if graficarUmbralesPersonalizado(widgets, unimedida, p["id_proyecto"], idequipo,
                                             tipo_vista, tipo_db, eje, estilo, silencioso=True):
                return
        except Exception:
            traceback.print_exc()
    idc = str(p["id_componente"]).partition("|")[0]
    umbrales = UmbralController.ctrlObtenerUmbralesInstrumentacion(
        p["id_proyecto"], idc, tipo_vista, tipo_db)
    if umbrales:
        GraficarUmbrales.draw_on_widget(widgets, umbrales, unimedida, eje, estilo, **kw)


# ───────────────────────── ACELERÓGRAFOS ─────────────────────────
# código del catálogo -> código de la vista
ACEL_TIPO = {"MGE": "AMA", "ACE": "AEV", "ACL": "ACE", "VEL": "AVE", "DSP": "ADE"}


def _rango_acelerografos(idp):
    return MetodosGenerales.obtenerRangoFechas(365)   # igual que el valor por defecto de la vista


def datos_acelerografos(p, lista, cfg):
    from controllers.AcelerografoController import AcelerografoController as A
    marcados = _equipos(lista, "Acelerógrafos")
    if len(marcados) != 1 or not marcados[0][1]:
        return None
    acelero = marcados[0][1][-1]                      # (nombre, idinstru, idacelerografo)
    info = A.ctrlObtenerInfoAcelerografo(acelero[1])
    tipo_eq = info[-1] if info else None              # MAGNITUD | XML | FTP_API
    tv, un = ACEL_TIPO[p["tipo"]], p["unidad"]
    print("ACEL tipo_eq:", tipo_eq, "| grafica:", tv, "| equipo:", acelero[0])
    idp = p["id_proyecto"]
    fi, ff = _rango(p, _rango_acelerografos)
    base = {"tipo_vista": tv, "fi": fi, "ff": ff, "unidad": un, "pluvio": None,
            "idacelero": acelero[2], "nombre": acelero[0]}

    if tv in ("AMA", "AEV"):
        if tipo_eq == "XML" or (tipo_eq == "FTP_API" and tv == "AMA"):
            return None                               # combinación sin gráfica (igual que la vista)
        es_evento = tv == "AEV"
        if cfg[16] == 0:
            datos = A.ctrlObtenerMagnitud(idp, marcados, incluir_ejes=es_evento)
        else:
            datos = A.ctrlObtenerMagnitudFechas(idp, marcados, fi, ff, incluir_ejes=es_evento)
        if not datos:
            return None
        unidad_txt = _UNI_ACEL.get(un, "cm/s²") if es_evento else None
        return {**base, "modo": "EVENTOS" if es_evento else "MAG", "datos": datos,
                "unidad_txt": unidad_txt, "modo_magnitud": es_evento and tipo_eq == "MAGNITUD"}

    # ACE / AVE / ADE
    if tipo_eq == "MAGNITUD":
        return None
    unidad_txt = _UNI_ACEL.get(un, "cm/s²") if tv == "ACE" else (
        f"{_UNI_LONG.get(un, 'cm')}/s" if tv == "AVE" else _UNI_LONG.get(un, "cm"))
    return {**base, "modo": "XML" if tipo_eq == "XML" else "TXT", "unidad_txt": unidad_txt}


def graf_acelerografos(w, p, k, cfg):
    from modules.acelerografos.graficarAcelerografos import (
        procesar_grafica_acelerografos, procesar_grafica_eventos)
    from modules.acelerografos.graficarArchivos import (
        procesar_aceleraciones_txt, procesar_graficos_acelerografos)
    idp, tv, modo = p["id_proyecto"], k["tipo_vista"], k["modo"]
    if modo in ("MAG", "EVENTOS"):
        if modo == "EVENTOS":
            f = procesar_grafica_eventos
            extra = {"on_click": None, "unidad": k["unidad_txt"], "modo_magnitud": k["modo_magnitud"]}
        else:
            f, extra = procesar_grafica_acelerografos, {}
        if cfg[16] == 0:
            f(w, idp, k["datos"], tipo=tv, **extra)
        else:
            f(w, idp, k["datos"], k["fi"], k["ff"], tipo=tv, **extra)
    elif modo == "TXT":      # FTP/API
        procesar_aceleraciones_txt(w, idp, k["idacelero"], k["nombre"], ruta_directa=None,
                                   tipo=tv, fecha=None, unidad=k["unidad_txt"])
    else:                    # XML
        dt = MetodosGenerales._parsear_fecha_segura(k["ff"])
        anodia = (dt.year, dt.timetuple().tm_yday)
        procesar_graficos_acelerografos(
            w, "AAC" if tv == "ACE" else tv, idp, k["idacelero"], k["nombre"],
            tv == "ACE" and k["unidad_txt"] == "g", anodia, "00:00:00", "23:59:59",
            unidad=k["unidad_txt"])
    _registrar_canvas(w)


def umb_acelerografos(w, p, k):
    try:
        idequipo = int(k["idacelero"])
    except Exception:
        idequipo = k["idacelero"]
    _umbrales_equipo(w, p, k["tipo_vista"], "ACELEROGRAFO", 1, idequipo, "y", "color",
                     tipo="ACELEROGRAFOS")


# ───────────────────────── INCLINÓMETROS ─────────────────────────
# tipo -> (titulo izq, titulo der, eje izq, eje der); {u} = unidad
INCLI_TXT = {
    "DIAB": ("Desplazamiento Incremental A", "Desplazamiento Incremental B",
             "Desplaz. Incremental ({u})", "Desplaz. Incremental ({u})"),
    "DINE": ("Desplazamiento Incremental E", "Desplazamiento Incremental N",
             "Desplaz. Incremental ({u})", "Desplaz. Incremental ({u})"),
    "DAAB": ("Desplazamiento Acumulado A", "Desplazamiento Acumulado B",
             "Desplaz. Acumulado ({u})", "Desplaz. Acumulado ({u})"),
    "DANE": ("Desplazamiento Acumulado E", "Desplazamiento Acumulado N",
             "Desplaz. Acumulado ({u})", "Desplaz. Acumulado ({u})"),
    "PAAB": ("Posición Absoluta A", "Posición Absoluta B",
             "Posición Absoluta ({u})", "Posición Absoluta ({u})"),
    "PANE": ("Posición Absoluta E", "Posición Absoluta N",
             "Posición Absoluta ({u})", "Posición Absoluta ({u})"),
    "CSAB": ("Checksum A", "Checksum B", "A ({u})", "B ({u})"),
}


def _params_incli():
    """Azimut, corrección y rint tal como los dejó el usuario en la vista de Inclinómetros."""
    try:
        from PySide6.QtWidgets import QSpinBox, QDoubleSpinBox
        from views.inclinometros_view import InclinometrosView as V
        m = V.main
        return (m.findChild(QSpinBox, "spin_azimut_inclinometros").value(),
                m.findChild(QSpinBox, "spin_correccion_inclinometros").value(),
                m.findChild(QDoubleSpinBox, "spin_rint_inclinometros").value())
    except Exception:
        return 0, 0, 0


def datos_inclinometros(p, lista, cfg):
    from controllers.InclinometroController import InclinometroController as IC
    from controllers.InterfazController import InterfazController
    if p["tipo"] not in INCLI_TXT:
        return None
    marcados = _equipos(lista, "Inclinómetros")
    if len(marcados) != 1:
        return None
    az, corr, rint = _params_incli()
    un = p["unidad"]
    datos = getattr(IC, "ctrlObtener" + p["tipo"])(p["id_proyecto"], marcados, un, az, corr, rint)
    if not datos:
        return None
    nombre, total, idinstru = "", 0, None
    for componente, equipos in marcados:
        _, idcomp, idproy = componente
        for nom, idi, _f in equipos:
            nombre, idinstru = nom, idi
            fechas = InterfazController.ctrlListarFechasInclinometro(idcomp, idi, idproy)
            if fechas:
                total = len(fechas)
    return {"datos": datos, "nombre": nombre, "total": total, "idinstru": idinstru,
            "unidad": un, "fi": None, "ff": None, "pluvio": None}


def graf_inclinometros(w, p, k, cfg):
    from PySide6.QtWidgets import QHBoxLayout, QWidget
    from modules.inclinometros.grafico2d import plot_2d_in_widget
    # La vista usa dos gráficas (A/B o N/E): se dibujan lado a lado dentro de `w`
    lay = w.layout() or QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    izq, der = QWidget(), QWidget()
    lay.addWidget(izq); lay.addWidget(der)
    k["paneles"] = [izq, der]
    t1, t2, e1, e2 = INCLI_TXT[p["tipo"]]
    u = _UNI_LONG.get(k["unidad"], "m")
    plot_2d_in_widget(p["id_proyecto"], izq, der, k["datos"],
                      f"{t1} - {k['nombre']}", f"{t2} - {k['nombre']}",
                      e1.format(u=u), e2.format(u=u), k["unidad"], p["tipo"], k["total"])


def umb_inclinometros(w, p, k):
    from controllers.InstrumentacionController import InstrumentacionController
    idequipo = InstrumentacionController.ctrlObtenerIdequipoInstrumentacion(k["idinstru"])
    _umbrales_equipo(k.get("paneles") or [w], p, p["tipo"], "INCLINOMETRO",
                     k["unidad"], idequipo, "x", "linea")

def _registrar_canvas(w):
    """El renderizador toma la figura de w.mpl_canvas; algunos módulos no lo asignan."""
    if getattr(w, "mpl_canvas", None) is not None:
        return
    from PySide6.QtWidgets import QWidget
    for c in w.findChildren(QWidget):
        if hasattr(c, "figure"):
            w.mpl_canvas = c
            return

# ───────────────────────── TDR ─────────────────────────
def datos_tdr(p, lista, cfg):
    from controllers.TDRController import TDRController
    marcados = _equipos(lista, "TDR")
    if not marcados:
        return None
    datos, fallas = TDRController.ctrlObtenerLecturasTDR(p["id_proyecto"], marcados, p["unidad"])
    if not datos:
        return None
    idinstru = marcados[0][1][0][1] if marcados[0][1] else None
    return {"datos": datos, "fallas": fallas, "idinstru": idinstru, "unidad": p["unidad"],
            "fi": None, "ff": None, "pluvio": None}


def graf_tdr(w, p, k, cfg):
    from modules.tdr.graficarImpedancia import GraficarImpedancia
    GraficarImpedancia.graficarImpedanciaTDR(
        p["id_proyecto"], w, k["datos"], k["fallas"], p["tipo"], k["unidad"])
    _registrar_canvas(w)


def umb_tdr(w, p, k):
    from controllers.InstrumentacionController import InstrumentacionController
    idequipo = InstrumentacionController.ctrlObtenerIdequipoInstrumentacion(k["idinstru"]) \
        if k["idinstru"] else None
    _umbrales_equipo(w, p, p["tipo"], "TDR", k["unidad"], idequipo, "x", "linea")

# Registro: agregar inclinómetros después = agregar una fila aquí
PROVEEDORES = {
    "DESPLAZAMIENTO": (datos_desplazamiento, graf_desplazamiento, umb_desplazamiento),
    "VELOCIDAD": (datos_velocidad, graf_velocidad, umb_velocidad),
    "CELDAS": (datos_celdas, graf_celdas, umb_celdas),
    "PIEZOMETROS": (datos_piezometros, graf_piezometros, umb_piezometros),
    "ACELEROGRAFOS": (datos_acelerografos, graf_acelerografos, umb_acelerografos),
    "INCLINOMETROS": (datos_inclinometros, graf_inclinometros, umb_inclinometros),
    "TDR": (datos_tdr, graf_tdr, umb_tdr),
}

from services.reportes.automatico.proveedor_analisis import PROVEEDOR_ANALISIS
PROVEEDORES["ANALISIS"] = PROVEEDOR_ANALISIS

from services.reportes.automatico.graficas_extra import registrar
registrar(PROVEEDORES)