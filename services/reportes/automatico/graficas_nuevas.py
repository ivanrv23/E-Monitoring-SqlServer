"""Gráficas nuevas del reporte: inclinómetros, piezómetros y celdas."""
import io
import traceback
from datetime import datetime, timedelta
from controllers.TiltmeterController import TiltmeterController
import numpy as np
import pandas as pd
from matplotlib import dates as mdates
from matplotlib.figure import Figure

FMT = "%Y-%m-%d %H:%M:%S"
FECHA_EVENTO = datetime(2026, 11, 27, 14, 59, 42)   # la del texto del resumen
DIAS_ANTES, DIAS_DESPUES = 7, 7                     # ventana de la variación de nivel

TIPOS_MAPA_INCLI = {"MCAL", "MAPA"}
TIPOS_SEGMENTO = {"VSEG", "SEGMENTO"}
TIPOS_MAPA_CELDAS = {"MC", "MAPA"}


def es_nuevo(p):
    modulo, tipo = p["modulo"], p["tipo"]
    return ((modulo == "INCLINOMETROS" and tipo in TIPOS_MAPA_INCLI | TIPOS_SEGMENTO)
            or (modulo == "PIEZOMETROS" and tipo == "VPE")
            or (modulo == "CELDAS" and tipo in TIPOS_MAPA_CELDAS))


def _png(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=150)
    return b.getvalue()


# ── Inclinómetros ──
def graficas_incli(p, lista, nombre):
    """[(titulo, png, None)] : mapa de calor y velocidad por segmento."""
    from controllers.InclinometroController import InclinometroController as IC
    from services.reportes.automatico.proveedores import _equipos, _params_incli
    from modules.inclinometros import mapacalor_inclinometros as mapa
    from modules.inclinometros import velocidadsegmento_inclinometros as seg

    marcados = _equipos(lista, "Inclinómetros")
    if not marcados or not marcados[0][1]:
        raise ValueError("no hay inclinómetro seleccionado")
    componente, equipos = marcados[0]
    idinstru = equipos[0][1]
    fechas_bd = IC.ctrlListarFechasInclinometro(componente[1], idinstru, p["id_proyecto"]) or []
    base = next((f[0] for f in fechas_bd if f[2] == 1), None)
    if not base:
        raise ValueError("el inclinómetro no tiene una lectura base marcada")
    datos = IC.ctrlObtenerDAAB(p["id_proyecto"], marcados, 1000, *_params_incli())
    if not datos:
        raise ValueError("sin lecturas de desplazamiento acumulado")

    fechas = sorted({d[1] for d in datos})
    profs = sorted({abs(d[2]) for d in datos})
    res = []
    for col, eje in ((3, "A"), (4, "B")):
        matriz = mapa.calcular_velocidad(datos, col, base, fechas, profs)
        fig = mapa.crear_figura(matriz, fechas, profs, f"Velocidad {eje} - {nombre}")
        res.append((f"Mapa de calor eje {eje}", _png(fig), None))

    info = IC.ctrlObtenerInfoInclinometro(idinstru)
    elevacion = float(info[7] or 0) if info else 0
    vel = [seg.calcular_velocidad(datos, col, base) for col in (3, 4)]
    if all(vel):
        valores = np.concatenate([np.ravel(v[1]) for v in vel]).astype(float)
        limite = max(0.01, 1.1 * np.nanmax(np.abs(valores)))
        for r, eje in zip(vel, "AB"):
            fig = seg.crear_figura(*r, f"{nombre} · Eje {eje}", elevacion, limite)
            res.append((f"Velocidad por segmento eje {eje}", _png(fig), None))
    return res


# ── Piezómetros ──
def variacion_nivel(p, lista, cfg):
    """[(nombre_piezometro, png)] : cambio de nivel (mm) respecto a la lectura previa al sismo."""
    from controllers.PiezometroController import PiezometroController as PC
    from views.piezometros_view import PiezometrosView

    ini = FECHA_EVENTO - timedelta(days=DIAS_ANTES)
    fin = FECHA_EVENTO + timedelta(days=DIAS_DESPUES)
    res = []
    # (tipo en el árbol, consulta, columna del nivel freático)
    for tipo, consulta, col in (
            ("Piezómetros Cuerda Vibrante", PC.ctrlCalcularPiezometrosCuerda, 8),
            ("Piezómetros Casagrande", PC.ctrlCalcularPiezometrosCasaGrande, 5)):
        marcados, _ = PiezometrosView.obtenerListaPiezometrosMarcados(lista, tipo)
        for region, piezo in marcados:
            try:
                filas = consulta(p["id_proyecto"], [(region, piezo)],
                                 ini.strftime(FMT), fin.strftime(FMT), cfg[16], 1)
                if not filas:
                    continue
                df = pd.DataFrame({
                    "fecha": pd.to_datetime([f[2] for f in filas], errors="coerce"),
                    "nivel": pd.to_numeric([f[col] for f in filas], errors="coerce"),
                }).dropna().sort_values("fecha")
                df = df[df["fecha"].between(ini, fin)]
                previas = df[df["fecha"] <= FECHA_EVENTO]
                if previas.empty or len(previas) == len(df):
                    continue          # hace falta una lectura antes y otra después
                delta = (df["nivel"] - previas["nivel"].iloc[-1]) * 1000

                fig = Figure(figsize=(10, 4.8))
                ax = fig.subplots()
                ax.plot(df["fecha"], delta, marker="o", markersize=3)
                ax.axvline(FECHA_EVENTO, color="red", linestyle="--", label="Sismo")
                ax.axhline(0, color="gray", linewidth=0.8)
                ax.set_title(f"Variación de nivel - {piezo[0]}")
                ax.set_ylabel("Variación (mm)")
                ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m %H:%M"))
                ax.grid(alpha=0.3)
                ax.legend()
                fig.autofmt_xdate()
                fig.tight_layout()
                res.append((str(piezo[0]), _png(fig)))
            except Exception:
                traceback.print_exc()   # un piezómetro con error no detiene los demás
    return res


# ── Celdas ──
def _mapa_celdas(idproyecto, lista):
    from models.CeldaModel import CeldaModel
    from views.celdas_view import CeldasView
    from utils.shared import mapaCalorCeldas as mc

    celdas, _ = CeldasView.obtenerListaCeldasMarcadas(lista, "Celdas de Asentamiento")
    ids = [celda[1] for _, celda in celdas if celda[1]]
    if not ids:
        return None
    filas, fin = CeldaModel.mdlObtenerLecturasMapaCalor(f"celda_detalle{idproyecto}", ids, None)
    if not filas:
        return None
    return _png(mc.crear_figura(*mc.calcular_matriz(filas, ids, fin)))


def mapas_celdas(idproyecto, configs, arbol):
    """[(titulo, detalle, png, None)] : un mapa por componente."""
    res, vistos = [], set()
    for c in configs:
        if c["id_componente"] in vistos:
            continue
        vistos.add(c["id_componente"])
        lista, _ = arbol.lista_para({"modulo": "CELDAS", "id_componente": c["id_componente"],
                                     "pluviometro": False})
        png = _mapa_celdas(idproyecto, lista) if lista else None
        if png:
            res.append(("Celdas de asentamiento", f"{c['equipo']} · Mapa de calor", png, None))
    return res


# ── Entrada única para el informe automático ──
def generar(p, lista, cfg):
    """[(codigo, titulo, png)] para un pedido de un tipo nuevo."""
    modulo, tipo = p["modulo"], p["tipo"]
    if modulo == "PIEZOMETROS":
        return [("VPE", f"Variación de nivel - {n}", png)
                for n, png in variacion_nivel(p, lista, cfg)]
    if modulo == "CELDAS":
        png = _mapa_celdas(p["id_proyecto"], lista)
        return [("MC", "Mapa de calor de celdas", png)] if png else []
    es_mapa = tipo in TIPOS_MAPA_INCLI
    prefijo, base = ("Mapa de calor", "MC") if es_mapa else ("Velocidad por segmento", "VS")
    return [(base + titulo[-1], titulo, png)          # MCA, MCB, VSA, VSB
            for titulo, png, _ in graficas_incli(p, lista, p["nombre_componente"])
            if titulo.startswith(prefijo)]

# ── Tiltmeter ──
TIPOS_TILTMETER = {"VAXY": "Variación Angular",
                   "temperatura": "Temperatura",
                   "versus": "X vs Y"}
UNIDADES = {"grados": "°", "mm_m": "mm/m", "rad": "rad"}


def lista_para(p):
    """([(componente, [(nombre, idinstru)])], nombre_componente)."""
    idcomp, _, sufijo = str(p["id_componente"]).partition("|")
    equipos, nombre = [], ""
    for comp, idc, idinstru, equipo, _ in TiltmeterController.ctrlListarEquipos(p["id_proyecto"]):
        if str(idc) == idcomp and sufijo in ("", str(idinstru), equipo):
            equipos.append((equipo, idinstru))
            nombre = comp
    return ([(nombre, equipos)] if equipos else []), nombre


def _series(proyecto, lista, unidad, dias):
    """Series recortadas a los últimos 'dias' desde la lectura más reciente."""
    res = []
    for s in TiltmeterController.ctrlObtenerSeries(proyecto, lista, unidad):
        df = pd.DataFrame({"fecha": pd.to_datetime(s["fechas"]),
                           "X": s["A"], "Y": s["B"], "T": s["T"]})
        if dias:
            df = df[df["fecha"] >= df["fecha"].max() - pd.Timedelta(days=int(dias))]
        res.append((s["nombre"], df))
    return res


def proveedor(p, lista, cfg):
    unidad = p.get("unidad") if p.get("unidad") in UNIDADES else "grados"
    series = _series(p["id_proyecto"], lista, unidad, p.get("dias", 30))
    if not series:
        return None
    return {"series": series, "unidad": unidad,
            "fi": f"{min(d['fecha'].min() for _, d in series):%Y-%m-%d}",
            "ff": f"{max(d['fecha'].max() for _, d in series):%Y-%m-%d}"}


def renderizar(p, k):
    tipo, unidad = p["tipo"], UNIDADES[k["unidad"]]
    fig = Figure(figsize=(10, 4.8))
    ax = fig.subplots()
    for nombre, df in k["series"]:
        if tipo == "temperatura":
            ax.plot(df["fecha"], df["T"], marker="o", markersize=3, label=nombre)
        elif tipo == "versus":
            ax.plot(df["X"], df["Y"], marker="o", markersize=3, label=nombre)
        else:
            linea, = ax.plot(df["fecha"], df["X"], label=f"{nombre} - X")
            ax.plot(df["fecha"], df["Y"], "--", color=linea.get_color(), label=f"{nombre} - Y")
    ax.set_title(f"{TIPOS_TILTMETER[tipo]} - {p['nombre_componente']}")
    if tipo == "versus":
        ax.set_xlabel(f"X ({unidad})")
        ax.set_ylabel(f"Y ({unidad})")
    else:
        ax.set_ylabel("Temperatura (°C)" if tipo == "temperatura" else f"Ángulo ({unidad})")
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m/%Y"))
        fig.autofmt_xdate()
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    return _png(fig)


def filas_tabla(proyecto, id_componente, dias=30, unidad="grados"):
    """Una fila por equipo. Acumulada = última lectura - primera del rango."""
    lista, _ = lista_para({"id_proyecto": proyecto, "id_componente": id_componente})
    filas = []
    for nombre, df in _series(proyecto, lista, unidad, dias):
        dx = df["X"].iloc[-1] - df["X"].iloc[0]
        dy = df["Y"].iloc[-1] - df["Y"].iloc[0]
        filas.append({"equipo": nombre,
                      "fecha_inicial": f"{df['fecha'].iloc[0]:%d/%m/%Y}",
                      "fecha_final": f"{df['fecha'].iloc[-1]:%d/%m/%Y}",
                      "x": round(float(dx), 5), "y": round(float(dy), 5),
                      "unidad": UNIDADES[unidad]})
    return filas