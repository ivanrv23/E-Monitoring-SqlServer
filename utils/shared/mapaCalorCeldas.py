from datetime import timedelta

import numpy as np
from matplotlib.figure import Figure
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch

DIAS_VISIBLES = 30    # columnas del mapa

LIMITES = [0, 0.2, 1, 3, 5, 6, float("inf")]   # mm/día
COLORES = ["#c8e6c0", "#81c77f", "#33a532", "#1b6e20", "#fafadc", "#ffff33"]
ETIQUETAS = ["VERDE 0–0.2 mm/día", "VERDE 0.2–1 mm/día", "VERDE 1–3 mm/día",
             "VERDE 3–5 mm/día", "AMARILLO 1 (≥ 5 mm/día)", "AMARILLO 2 (≥ 6 mm/día)"]
SIN_DATO = "#f0f0f0"


def _velocidad(lecturas, dia):
    """Asentamiento acumulado / (fecha actual - fecha base), en mm/día, o None.

    Fecha base: primera lectura de la celda.
    Fecha actual: última lectura registrada hasta `dia`.
    """
    hasta_dia = [(f, m) for f, m in lecturas if f.date() <= dia]
    if len(hasta_dia) < 2:
        return None
    fecha_base, medida_base = hasta_dia[0]
    fecha_actual, medida_actual = hasta_dia[-1]
    dt = (fecha_actual - fecha_base).total_seconds() / 86400.0
    if dt < 1:   # lecturas muy juntas exageran la velocidad
        return None
    return abs(medida_actual - medida_base) * 1000.0 / dt   # medida en metros


def calcular_matriz(filas, ids, fecha_fin, fecha_ini=None):
    """filas: (id_instrumentacion, nombre, fecha, medida_m) ordenadas por fecha.

    Debe incluir todas las lecturas desde la primera de cada celda.
    """
    nombres, series = {}, {}
    for idinstr, nombre, fecha, medida in filas:
        nombres[str(idinstr)] = nombre
        series.setdefault(str(idinstr), []).append((fecha, float(medida)))

    inicio = fecha_fin - timedelta(days=DIAS_VISIBLES - 1)
    if fecha_ini and inicio < fecha_ini <= fecha_fin:
        inicio = fecha_ini
    dias = [inicio + timedelta(days=i) for i in range((fecha_fin - inicio).days + 1)]

    etiquetas, matriz = [], []
    for idinstr in map(str, ids):          # respeta el orden del árbol
        if idinstr not in series:
            continue
        fila = []
        for dia in dias:
            v = _velocidad(series[idinstr], dia)
            fila.append(np.nan if v is None else v)
        etiquetas.append(nombres[idinstr])
        matriz.append(fila)
        h = [(f, m) for f, m in series[idinstr] if f.date() <= fecha_fin]
        if h:
            print(nombres[idinstr], "| base:", h[0], "| actual:", h[-1],
                  "| lecturas:", len(h), "| mm/día:", fila[-1])
    return etiquetas, dias, np.array(matriz, dtype=float)


def crear_figura(etiquetas, dias, matriz):
    fig = Figure(figsize=(9, 7), dpi=100, facecolor="white")
    ax = fig.add_subplot(111)
    cmap = ListedColormap(COLORES)
    cmap.set_bad(SIN_DATO)
    norm = BoundaryNorm(LIMITES[:-1] + [1e12], cmap.N)
    n_filas, n_cols = matriz.shape
    ax.pcolormesh(np.ma.masked_invalid(matriz), cmap=cmap, norm=norm,
                  edgecolors="white", linewidth=1)
    ax.invert_yaxis()
    ax.set_yticks(np.arange(n_filas) + 0.5, etiquetas, fontsize=8)
    pos = list(range(0, n_cols, 2))
    ax.set_xticks([p + 0.5 for p in pos], [dias[p].strftime("%d/%m/%Y") for p in pos],
                  rotation=90, ha="center", fontsize=8)
    ax.set_xlabel("Fechas", fontsize=10)
    ax.tick_params(length=0)
    ax.tick_params(axis="x", length=3)   # marquitas bajo cada fecha
    for borde in ax.spines.values():
        borde.set_visible(False)
    fig.suptitle("Velocidad de asentamiento por celda y día", fontsize=11, fontweight="bold", y=0.98)
    parches = [Patch(facecolor=c, edgecolor="#999999", label=t)
               for c, t in zip(COLORES, ETIQUETAS)]
    fig.legend(handles=parches, loc="lower center", ncol=3, fontsize=7,
               frameon=False, bbox_to_anchor=(0.5, 0.03))
    fig.subplots_adjust(left=0.10, right=0.98, top=0.92, bottom=0.26)
    return fig


def _vaciar(layout):
    """Quita todo del layout, incluidos los sub-layouts (barras de herramientas)."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            _vaciar(item.layout())
            item.layout().deleteLater()


def graficar_mapa_calor(widget, filas, ids, fecha_fin, fecha_ini=None):
    """Dibuja el mapa dentro del widget. Devuelve False si no hay datos."""
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
    from PySide6.QtWidgets import QVBoxLayout

    layout = widget.layout() or QVBoxLayout(widget)
    if not filas:
        from utils.shared.graficaDesplazamientoVelocidad import limpiar_widget
        limpiar_widget(widget)
        return False
    _vaciar(layout)
    fig = crear_figura(*calcular_matriz(filas, ids, fecha_fin, fecha_ini))
    canvas = FigureCanvasQTAgg(fig)
    layout.addWidget(canvas, 1)                               # primero el gráfico
    layout.addWidget(NavigationToolbar2QT(canvas, widget))    # la barra, abajo
    return True