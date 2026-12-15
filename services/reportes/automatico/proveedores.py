import traceback
from utils.common.metodosGenerales import MetodosGenerales
from services.reportes.automatico.catalogo_graficas import (
    ANGULOS, FACTORES_VELOCIDAD, etiquetas, tiempo_idx)

FMT = "%Y-%m-%d %H:%M:%S"
COL_CUERDA = {"NF": 8, "NI": 9, "NA": 10, "PB": 7, "FP": 5, "TP": 6}
COL_MANUAL = {"NF": 5, "NI": 6, "NA": 7}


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


# Registro: agregar inclinómetros después = agregar una fila aquí
PROVEEDORES = {
    "DESPLAZAMIENTO": (datos_desplazamiento, graf_desplazamiento, umb_desplazamiento),
    "VELOCIDAD": (datos_velocidad, graf_velocidad, umb_velocidad),
    "CELDAS": (datos_celdas, graf_celdas, umb_celdas),
    "PIEZOMETROS": (datos_piezometros, graf_piezometros, umb_piezometros),
}