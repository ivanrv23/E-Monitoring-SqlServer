"""Gráficas de anexos que no existen en las vistas.
Guardar como services/reportes/automatico/graficas_extra.py"""
from datetime import datetime, timedelta

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from PySide6.QtWidgets import QVBoxLayout

FMT = "%Y-%m-%d %H:%M:%S"

# Escala copiada de la leyenda del PDF (mm/día). CONFIRMA que sean tus umbrales
# y que el cálculo VI realmente venga en mm/día.
LIMITES = [0, 0.2, 1, 3, 5, 6, float("inf")]
LIMITE_ROJO = 25   # mm/día; cámbialo según el umbral del equipo
COLORES_INCLI  = ["#c7e9c0", "#7fc97f", "#2ca02c", "#17641b", "#f7f7d4", "#ffff33"]
NOMBRES = ["0–0.2", "0.2–1", "1–3", "3–5", "≥ 5 (amarillo 1)", "≥ 6 (amarillo 2)"]


def _figura(w, alto):
    canvas = FigureCanvasQTAgg(Figure(figsize=(10, alto), layout="constrained"))
    lay = w.layout() or QVBoxLayout(w)
    lay.addWidget(canvas)
    w.mpl_canvas = canvas          # de aquí la toma el renderizador
    return canvas.figure.add_subplot()


def _horas(p):
    ini = datetime.strptime(p["fecha_inicio"], FMT)
    fin = datetime.strptime(p["fecha_fin"], FMT)
    return (fin - ini).total_seconds() / 3600


# ── Piezómetros: variación post evento ──
def datos_variacion(p, lista, cfg, base):
    from views.tabla_instrumentos import _series, _velocidad_por_dia
    if _horas(p) <= 12:            # no tiene versión de "últimas 12 horas"
        return None
    k = base(dict(p, tipo="NA", unidad=1), lista, cfg)
    if not k:
        return None
    valores = {c: _velocidad_por_dia(s) for c, s in _series(k, k["valor"]).items()}
    valores = {c: v for c, v in valores.items() if v is not None}
    return {"valores": valores} if valores else None


def graf_variacion(w, p, k):
    items = sorted(k["valores"].items(), key=lambda x: abs(x[1]))
    codigos, valores = zip(*items)
    ax = _figura(w, max(3, 0.35 * len(items) + 1.5))
    barras = ax.barh(codigos, valores, color="#1f4e79")
    ax.bar_label(barras, labels=[f"{v:+.4f} m/d" for v in valores], padding=3, fontsize=8)
    tope = max(abs(v) for v in valores) * 1.5 or 0.01
    ax.set_xlim(-tope, tope)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Variación (m/d)")
    ax.set_title(p.get("nombre_componente", ""))

    from controllers.UmbralController import UmbralController
    idc = str(p["id_componente"]).partition("|")[0]
    umbrales = UmbralController.ctrlObtenerUmbralesInstrumentacion(
        p["id_proyecto"], idc, "NA", "PIEZOMETROCUERDA")
    previo = 0
    for u in sorted(umbrales or [], key=lambda x: float(x[6])):
        valor = float(u[6])
        ax.axvspan(previo, valor, color=u[4], alpha=0.4, zorder=0)
        ax.axvspan(-valor, -previo, color=u[4], alpha=0.4, zorder=0)
        previo = valor
    ax.set_xlim(-max(tope, previo), max(tope, previo))

# ── Celdas: mapa de calor de velocidad ──
def datos_mapa(p, lista, cfg, base):
    from views.tabla_instrumentos import _series
    por_hora = _horas(p) <= 12
    fin = datetime.strptime(p["fecha_fin"], FMT)
    k = base(dict(p, tipo="AA", unidad=1000,
                  fecha_inicio=(fin - timedelta(days=45)).strftime(FMT)), lista, cfg)
    if not k:
        return None
    paso = timedelta(hours=1) if por_hora else timedelta(days=1)
    ultimo = fin.replace(minute=0, second=0, microsecond=0)
    if not por_hora:
        ultimo = ultimo.replace(hour=0)
    tiempos = [ultimo - paso * i for i in range(11 if por_hora else 28, -1, -1)]
    celdas = {}
    for codigo, serie in _series(k, k["ubic"]).items():
        celdas[codigo] = {}
        for t in tiempos:
            actual = [x for x in serie if t <= x[0] < t + paso]
            if not actual:
                continue
            f1, v1 = actual[-1]
            antes = [x for x in serie if x[0] <= f1 - timedelta(days=15)]
            if antes:
                f0, v0 = antes[-1]
                celdas[codigo][t] = (v1 - v0) / ((f1 - f0).total_seconds() / 86400)
    if not any(celdas.values()):
        return None
    return {"celdas": celdas, "tiempos": tiempos, "por_hora": por_hora}

def graf_mapa(w, p, k):
    codigos = sorted(k["celdas"])
    tiempos = k["tiempos"]
    nan = float("nan")
    matriz = [[abs(k["celdas"][c][t]) if t in k["celdas"][c] else nan for t in tiempos]
              for c in codigos]
    ax = _figura(w, max(4, 0.3 * len(codigos) + 2))
    cmap = ListedColormap(COLORES_INCLI)
    cmap.set_bad("#eeeeee")
    norma = BoundaryNorm(LIMITES[:-1] + [1e9], cmap.N)
    ax.imshow(matriz, cmap=cmap, norm=norma, aspect="auto", interpolation="nearest")
    salto = max(1, len(tiempos) // 14)
    pos = list(range(0, len(tiempos), salto))
    formato = "%H:00" if k["por_hora"] else "%d/%m"
    ax.set_xticks(pos, [tiempos[i].strftime(formato) for i in pos], rotation=45, fontsize=8)
    ax.set_yticks(range(len(codigos)), codigos, fontsize=8)
    unidad = "hora" if k["por_hora"] else "día"
    ax.set_title(f"{p.get('nombre_componente', '')}\n"
                 f"Velocidad de asentamiento por celda y {unidad} (mm/día)", fontsize=10)
    leyenda = [Patch(color=c, label=n) for c, n in zip(COLORES_INCLI , NOMBRES)]
    leyenda.append(Patch(color="#eeeeee", label="sin lectura"))
    ax.figure.legend(handles=leyenda, loc="outside lower center", ncols=4, fontsize=7)


EXTRAS = {("PIEZOMETROS", "VPE"): (datos_variacion, graf_variacion),
          ("CELDAS", "MCV"): (datos_mapa, graf_mapa)}


def registrar(proveedores):
    """Envuelve los proveedores existentes; los demás cálculos no cambian."""
    for modulo in ("PIEZOMETROS", "CELDAS"):
        datos, graf, umb = proveedores[modulo]

        def nuevo_datos(p, lista, cfg, datos=datos):
            extra = EXTRAS.get((p["modulo"], p["tipo"]))
            return extra[0](p, lista, cfg, datos) if extra else datos(p, lista, cfg)

        def nuevo_graf(w, p, k, cfg, graf=graf):
            extra = EXTRAS.get((p["modulo"], p["tipo"]))
            return extra[1](w, p, k) if extra else graf(w, p, k, cfg)

        def nuevo_umb(w, p, k, umb=umb):
            if (p["modulo"], p["tipo"]) not in EXTRAS:
                umb(w, p, k)

        proveedores[modulo] = (nuevo_datos, nuevo_graf, nuevo_umb)


import io
from datetime import timedelta, datetime
from matplotlib.figure import Figure
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from controllers.InclinometroController import InclinometroController as IC

FMT = "%Y-%m-%d %H:%M:%S"
LIMITE_ROJO = 25   # mm/día; cámbialo según el umbral del equipo
COLORES_INCLI = ["#c7e9c0", "#7fc97f", "#2ca02c", "#17641b", "#f7f7d4", "#ffff33", "#ff9900", "#ff0000"]


def _png(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=150)
    return b.getvalue()


def _leer(p, lista):
    from services.reportes.automatico.proveedores import _equipos, _params_incli
    marcados = _equipos(lista, "Inclinómetros")
    filas = IC.ctrlObtenerDAAB(p["id_proyecto"], marcados, 1000, *_params_incli())
    lecturas = {}
    for _n, fecha, prof, a, b in filas or []:
        lecturas.setdefault(fecha, {})[abs(float(prof))] = (float(a), float(b))
    return lecturas


def _segmentos(lectura):
    """Movimiento de cada tramo, a partir del acumulado (de abajo hacia arriba)."""
    res, ant = {}, (0, 0)
    for prof in sorted(lectura, reverse=True):
        a, b = lectura[prof]
        res[prof] = (a - ant[0], b - ant[1])
        ant = (a, b)
    return res


def _mapa(lecturas, fechas, desde, nombre):
    pares = [(x, y) for x, y in zip(fechas, fechas[1:]) if y >= desde]
    if not pares:
        return None
    profs = sorted({z for f in fechas for z in lecturas[f]})
    seg = {f: _segmentos(lecturas[f]) for f in fechas}
    matriz = []
    for z in profs:
        fila = []
        for x, y in pares:
            if z in seg[x] and z in seg[y]:
                dias = max((y - x).total_seconds() / 86400, 1 / 24)
                da, db = (seg[y][z][i] - seg[x][z][i] for i in (0, 1))
                fila.append((da * da + db * db) ** 0.5 / dias)
            else:
                fila.append(float("nan"))
        matriz.append(fila)
    lim = [LIMITE_ROJO * k for k in (0, .025, .05, .075, .1, 1/3, 2/3, 1)] + [1e9]
    cmap = ListedColormap(COLORES_INCLI)
    cmap.set_bad("#bbbbbb")
    fig = Figure(figsize=(8, 6), layout="constrained")
    ax = fig.add_subplot()
    ax.imshow(matriz, cmap=cmap, norm=BoundaryNorm(lim, cmap.N), aspect="auto", interpolation="nearest")
    px = range(0, len(pares), max(1, len(pares) // 6))
    py = range(0, len(profs), max(1, len(profs) // 12))
    ax.set_xticks(px, [pares[i][1].strftime("%d/%m %H:%M") for i in px], fontsize=7)
    ax.set_yticks(py, [f"{profs[i]:.1f}" for i in py], fontsize=7)
    ax.set_ylabel("profundidad (m)")
    ax.set_title(nombre)
    etiquetas = [f"{lim[i]:.2f}-{lim[i+1]:.2f}" for i in range(7)] + [f"≥ {LIMITE_ROJO} mm/d"]
    fig.legend(handles=[Patch(color=c, label=t) for c, t in zip(COLORES_INCLI, etiquetas)],
               loc="outside lower center", ncols=4, fontsize=7)
    return _png(fig)


def _perfil(lecturas, f0, f24, f1, nombre):
    fig = Figure(figsize=(8, 6), layout="constrained")
    ejes = fig.subplots(1, 2, sharey=True)
    fondo = max(lecturas[f1])
    for i, ax in enumerate(ejes):
        for f, color, txt in ((f0, "#bbbbbb", "Inicio ventana"), (f24, "#777777", "24 h antes"),
                              (f1, "#1f4e79", "Actual")):
            profs = sorted(lecturas[f])
            ax.plot([lecturas[f][z][i] for z in profs], [fondo - z for z in profs],
                    color=color, label=f"{txt} {f:%d/%m %H:%M}")
        ax.axvline(0, color="gray", linewidth=0.8)
        ax.set_xlabel(f"eje {'AB'[i]} (mm)")
        ax.grid(alpha=0.3)
    ejes[0].set_ylabel("cota (m)")
    fig.suptitle(nombre)
    fig.legend(*ejes[0].get_legend_handles_labels(), loc="outside lower center", ncols=3, fontsize=8)
    return _png(fig)


def _cambio(lecturas, f0, f1, nombre):
    s0, s1 = _segmentos(lecturas[f0]), _segmentos(lecturas[f1])
    dias = max((f1 - f0).total_seconds() / 86400, 1 / 24)
    fondo = max(s1)
    profs = [z for z in s1 if z in s0]
    vel = [(s1[z][0] - s0[z][0]) / dias for z in profs]
    fig = Figure(figsize=(8, 6), layout="constrained")
    ax = fig.add_subplot()
    ax.set_facecolor("#abd9ab")
    ax.barh([fondo - z for z in profs], vel, height=0.4, color="#1c2833")
    tope = max(map(abs, vel), default=0) * 1.2 or 0.01
    ax.set_xlim(-tope, tope)
    ax.set_xlabel("velocidad del segmento en la ventana, eje A (mm/día)")
    ax.set_ylabel("cota (m)")
    ax.set_title(nombre)
    return _png(fig)


def graficas_incli(p, lista, nombre):
    """Devuelve [(titulo, png, png_12h)]."""
    lecturas = _leer(p, lista)
    fechas = sorted(lecturas)
    if len(fechas) < 2:
        return []
    largo = datetime.strptime(p["fecha_fin"], FMT) - datetime.strptime(p["fecha_inicio"], FMT)
    fin = fechas[-1]                       # la ventana termina en la última lectura
    ventana = [f for f in fechas if f >= fin - largo]
    if len(ventana) < 2:
        ventana = fechas[-2:]
    f0 = ventana[0]
    res = [("Mapa de calor profundidad × lectura",
            _mapa(lecturas, ventana, f0, nombre),
            _mapa(lecturas, fechas, fin - timedelta(hours=12), nombre)),
           ("Cambio por segmento", _cambio(lecturas, f0, fin, nombre), None)]
    return [r for r in res if r[1]]


import io
import traceback
from datetime import datetime, timedelta

from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.dates import DateFormatter, DayLocator, HourLocator
from matplotlib.figure import Figure
from matplotlib.patches import Patch

FMT = "%Y-%m-%d %H:%M:%S"
SUAVIZADAS = {"CA-06"}      # celdas con media móvil (salen marcadas con *)
DIAS_MEDIA = 30
DIAS_VEL = 15

LIMITES_CELDAS = [0, 0.2, 1, 3, 5, 6, 1e9]     # mm/día
COLORES_CELDAS = ["#c7e9c0", "#7fc97f", "#2ca02c", "#17641b", "#f7f7d4", "#ffff33"]
NOMBRES_CELDAS = ["VERDE 0–0.2 mm/día", "VERDE 0.2–1 mm/día", "VERDE 1–3 mm/día",
           "VERDE 3–5 mm/día", "AMARILLO 1 (≥ 5 mm/día)", "AMARILLO 2 (≥ 6 mm/día)"]
SIN_DATO = "#f2f2f2"

PALETAS = {
    "SA": ["#4472c4", "#ed7d31", "#a5a5a5", "#ffc000", "#5b9bd5", "#70ad47", "#264478"],
    "CA": ["#9e480e", "#636363", "#997300", "#255e91", "#43682b", "#698ed0",
           "#f1975a", "#b7b7b7", "#ffcd33"],
}


def _figura_celdas():
    return Figure(figsize=(7, 5.8), layout="constrained", linewidth=1.5, edgecolor="black")


def _png_celdas(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=150, edgecolor=fig.get_edgecolor())
    return b.getvalue()


def _media_movil(serie):
    res, ini, suma = [], 0, 0.0
    for i, (f, v) in enumerate(serie):
        suma += v
        while serie[ini][0] < f - timedelta(days=DIAS_MEDIA):
            suma -= serie[ini][1]
            ini += 1
        res.append((f, suma / (i - ini + 1)))
    return res


def _nombre(codigo):
    return codigo + "*" if codigo in SUAVIZADAS else codigo


def _nota(fig, series):
    if SUAVIZADAS & set(series):
        fig.axes[0].set_xlabel(f"* media móvil de {DIAS_MEDIA} días aplicada.", fontsize=8)


def _mapa_celdas(series, fin, por_hora):
    paso = timedelta(hours=1) if por_hora else timedelta(days=1)
    ultimo = fin.replace(minute=0, second=0, microsecond=0)
    if not por_hora:
        ultimo = ultimo.replace(hour=0)
    tiempos = [ultimo - paso * i for i in range(11 if por_hora else 28, -1, -1)]
    codigos = sorted(series)
    matriz = []
    for c in codigos:
        fila = []
        for t in tiempos:
            v = float("nan")
            actual = [x for x in series[c] if t <= x[0] < t + paso and x[0] <= fin]
            if actual:
                f1, v1 = actual[-1]
                antes = [x for x in series[c] if x[0] <= f1 - timedelta(days=DIAS_VEL)]
                if antes:
                    f0, v0 = antes[-1]
                    v = abs(v1 - v0) / ((f1 - f0).total_seconds() / 86400)
            fila.append(v)
        matriz.append(fila)

    fig = _figura_celdas()
    ax = fig.add_subplot()
    cmap = ListedColormap(COLORES_CELDAS)
    cmap.set_bad(SIN_DATO)
    ax.imshow(matriz, cmap=cmap, norm=BoundaryNorm(LIMITES_CELDAS, cmap.N),
              aspect="auto", interpolation="nearest")
    # líneas blancas entre celdas
    ax.set_xticks([i - 0.5 for i in range(1, len(tiempos))], minor=True)
    ax.set_yticks([i - 0.5 for i in range(1, len(codigos))], minor=True)
    ax.grid(which="minor", color="white", linewidth=1.2)
    ax.tick_params(which="both", length=0)
    for lado in ax.spines.values():
        lado.set_visible(False)

    pos = range(0, len(tiempos), 1 if por_hora else 2)
    formato = "%H:00" if por_hora else "%d/%m"
    ax.set_xticks(list(pos), [tiempos[i].strftime(formato) for i in pos], rotation=45, fontsize=7)
    ax.set_yticks(range(len(codigos)), [_nombre(c) for c in codigos], fontsize=7)

    unidad = "hora" if por_hora else "día"
    fig.suptitle(f"Velocidad de asentamiento por celda y {unidad}", fontsize=10, fontweight="bold")
    previo = "últimas 12 horas · " if por_hora else ""
    ax.set_title(f"{previo}ventana de {DIAS_VEL} días · mm/día", fontsize=8, color="gray")

    leyenda = [Patch(facecolor=c, edgecolor="gray", label=n) for c, n in zip(COLORES_CELDAS, NOMBRES_CELDAS)]
    leyenda.append(Patch(facecolor=SIN_DATO, edgecolor="gray",
                         label="sin lectura en esa hora" if por_hora else "sin lectura en la ventana"))
    fig.legend(handles=leyenda, loc="outside lower center", ncols=4, fontsize=6.5, frameon=False)
    _nota(fig, codigos)
    return _png_celdas(fig)


def _lineas(series, proyecto, ini, fin, por_hora):
    """El cero es la primera lectura de la ventana larga, también en las 12 horas."""
    desde = fin - timedelta(hours=12) if por_hora else ini
    fig = _figura_celdas()
    ax = fig.add_subplot()
    paleta = PALETAS.get(proyecto, PALETAS["SA"])
    hay = False
    for i, codigo in enumerate(sorted(series)):
        ventana = [(f, v) for f, v in series[codigo] if ini <= f <= fin]
        if not ventana:
            continue
        cero = ventana[0][1]
        x = [f for f, _ in ventana]
        y = [v - cero for _, v in ventana]
        if por_hora:    # incluye la lectura previa para que la línea llegue al borde
            primero = next((n for n, f in enumerate(x) if f >= desde), None)
            if primero is None:
                continue
            corte = max(primero - 1, 0)
            x, y = x[corte:], y[corte:]
        ax.plot(x, y, color=paleta[i % len(paleta)], linewidth=1, label=_nombre(codigo))
        hay = True
    if not hay:
        return None
    ax.set_xlim(desde, fin)
    if por_hora:
        visibles = [v for l in ax.lines for f, v in zip(l.get_xdata(), l.get_ydata()) if f >= desde]
        margen = (max(visibles + [0]) - min(visibles + [0])) * 0.1 or 1
        ax.set_ylim(min(visibles + [0]) - margen, max(visibles + [0]) + margen)
    ax.xaxis.set_major_locator(HourLocator() if por_hora
                               else DayLocator(interval=max(1, (fin - ini).days // 7)))
    ax.xaxis.set_major_formatter(DateFormatter("%H:00" if por_hora else "%d/%m"))
    ax.tick_params(labelsize=7)
    ax.grid(axis="y", color="#dddddd")
    ax.axhline(0, color="gray", linewidth=0.8)
    ax.set_ylabel("Deformación Vertical", fontsize=8, fontweight="bold")
    ax.set_title(f"Proyecto {proyecto}" + (" · últimas 12 horas" if por_hora else ""),
                 fontsize=10, fontweight="bold")
    fig.legend(loc="outside lower center", ncols=5, fontsize=7, frameon=False)
    _nota(fig, series)
    return _png_celdas(fig)


def _leer_celdas(idproyecto, configs, arbol, cfg, desde, fin):
    """{sector: {codigo: [(fecha, mm)]}} juntando todas las fases del sector."""
    from services.reportes.automatico.proveedores import datos_celdas
    from views.tabla_instrumentos import _series
    sectores, omitidos, vistos = {}, [], set()
    for c in configs:
        if c["id_componente"] in vistos:
            continue
        vistos.add(c["id_componente"])
        try:
            p = {"id_proyecto": idproyecto, "modulo": "CELDAS", "tipo": "AA", "unidad": 1000,
                 "id_componente": c["id_componente"], "pluviometro": False,
                 "fecha_inicio": desde.strftime(FMT), "fecha_fin": fin.strftime(FMT)}
            lista, _ = arbol.lista_para(p)
            k = datos_celdas(p, lista, cfg) if lista else None
            if not k:
                omitidos.append(f"Celdas · {c['equipo']}: sin datos")
                continue
            sector = str(c["equipo"]).split(" – ")[0].split("|")[0].strip()
            sectores.setdefault(sector, {}).update(_series(k, k["ubic"]))
        except Exception as e:
            traceback.print_exc()
            omitidos.append(f"Celdas · {c['equipo']}: error ({e})")
    return sectores, omitidos

def tipo_por_nombre(modulo, *palabras):
    """Busca la clave del cálculo por su nombre en el catálogo."""
    from services.reportes.automatico.catalogo_graficas import TIPOS
    for clave, nombre in TIPOS[modulo].items():
        if all(x.lower() in nombre.lower() for x in palabras):
            return clave
    raise ValueError(f"No existe el cálculo {palabras} en {modulo}")

def graficas_celdas(idproyecto, configs, arbol, cfg):
    """Devuelve ([(titulo, detalle, png, png_12h)], [omitidos])."""
    from services.reportes.automatico.proveedores import PROVEEDORES
    from services.reportes.automatico.renderizador import renderizar
    from services.reportes.automatico.catalogo_graficas import tiempos_para, unidades_para
    if not configs:
        return [], []
    fin = datetime.now()
    rangos = [c["rango"] for c in configs]
    minimo = 29 + DIAS_VEL + DIAS_MEDIA + 1      # historia que necesita el mapa
    desde = (datetime(2000, 1, 1) if 0 in rangos
             else fin - timedelta(days=max(minimo, *rangos)))
    sectores, omitidos = _leer_celdas(idproyecto, configs, arbol, cfg, desde, fin)

    res, titulo = [], "Celdas de asentamiento"
    for sector, series in sectores.items():
        series = {c: _media_movil(s) if c in SUAVIZADAS else s for c, s in series.items()}
        if series:
            ultima = max(s[-1][0] for s in series.values())
            reciente = ultima >= fin - timedelta(hours=12)
            res.append((titulo, f"{sector} · Mapa de calor de celdas de asentamiento",
                        _mapa_celdas(series, ultima, False),
                        _mapa_celdas(series, fin, True) if reciente else None))

        vistos = set()
        for c in configs:
            nombre_sector = str(c["equipo"]).split(" – ")[0].split("|")[0].strip()
            if nombre_sector != sector or c["id_componente"] in vistos:
                continue
            vistos.add(c["id_componente"])
            try:
                ini = fin - timedelta(days=c["rango"]) if c["rango"] else datetime(2000, 1, 1)
                p = {"id_proyecto": idproyecto, "modulo": "CELDAS", "tipo": "AA",
                     "unidad": c["unidad_valor"] if c["calculo"] == "AA"
                               else unidades_para("CELDAS", "AA")[0][1],
                     "id_componente": c["id_componente"], "pluviometro": True,
                     "tiempo": tiempos_para("CELDAS", "AA")[0][1],
                     "fecha_inicio": ini.strftime(FMT), "fecha_fin": fin.strftime(FMT)}
                lista, p["nombre_componente"] = arbol.lista_para(p)
                k = PROVEEDORES["CELDAS"][0](p, lista, cfg) if lista else None
                if not k:
                    omitidos.append(f"Celdas · {c['equipo']}: sin datos")
                    continue
                png = renderizar(p, k, cfg)

                horas = next((t[1] for t in tiempos_para("CELDAS", "AA")
                              if "hora" in str(t[0]).lower()), p["tiempo"])
                p12 = dict(p, tiempo=horas,
                           fecha_inicio=(fin - timedelta(hours=12)).strftime(FMT))
                k12 = PROVEEDORES["CELDAS"][0](p12, lista, cfg)
                res.append((titulo, f"{c['equipo']} · Asentamiento acumulado", png,
                            renderizar(p12, k12, cfg) if k12 else None))
            except Exception as e:
                traceback.print_exc()
                omitidos.append(f"Celdas · {c['equipo']}: error ({e})")
    return res, omitidos