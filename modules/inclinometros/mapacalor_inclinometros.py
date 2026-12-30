"""Mapa de calor de velocidad (mm/día): profundidad (Y) x fecha (X)."""
from datetime import datetime

import numpy as np
from matplotlib.figure import Figure
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from PySide6.QtWidgets import QVBoxLayout

LIMITES = [0.38, 0.75, 1.13, 1.5, 5, 10, 15]   # mm/día
COLORES = ["#c6e8c0", "#7fc97f", "#2ca02c", "#1b5e20",
           "#f7f7dc", "#f8f82a", "#ff9800", "#ff0000"]
MAX_ETIQUETAS_X = 20


def calcular_velocidad(datos, columna, fecha_base, fechas, profundidades):
    """|desplazamiento acumulado| / (fecha de lectura - fecha base), en mm/día."""
    col = {f: j for j, f in enumerate(fechas)}
    fil = {p: i for i, p in enumerate(profundidades)}
    velocidad = np.full((len(profundidades), len(fechas)), np.nan)
    for fila in datos:
        fecha = fila[1]
        dias = (fecha - fecha_base).total_seconds() / 86400
        if dias > 0:
            velocidad[fil[abs(fila[2])], col[fecha]] = abs(fila[columna]) / dias
    return velocidad


def _texto_fecha(fecha):
    return fecha.strftime("%d/%m/%Y") if isinstance(fecha, datetime) else str(fecha)[:10]


def crear_figura(matriz, fechas, profundidades, titulo):
    fig = Figure(figsize=(6, 7), dpi=100, facecolor="white", layout="constrained")
    ax = fig.add_subplot(111)

    cmap = ListedColormap(COLORES)
    cmap.set_bad("white")
    norm = BoundaryNorm([0] + LIMITES + [1e9], cmap.N)
    ax.pcolormesh(np.ma.masked_invalid(matriz), cmap=cmap, norm=norm)
    ax.invert_yaxis()

    paso_y = max(1, len(profundidades) // 25)
    pos_y = range(0, len(profundidades), paso_y)
    ax.set_yticks([p + 0.5 for p in pos_y], [f"{profundidades[p]:g}" for p in pos_y], fontsize=8)
    paso_x = max(1, int(np.ceil(len(fechas) / MAX_ETIQUETAS_X)))
    pos_x = range(0, len(fechas), paso_x)
    ax.set_xticks([p + 0.5 for p in pos_x], [_texto_fecha(fechas[p]) for p in pos_x],
                  rotation=90, fontsize=8)
    ax.set_title(titulo, fontsize=10)
    ax.set_xlabel("Fechas")
    ax.set_ylabel("Profundidad (m)")

    textos = [f"{a:g} - {b:g}" for a, b in zip([0] + LIMITES, LIMITES)]
    textos.append(f"≥ {LIMITES[-1]:g} mm/d")
    leyenda = [Patch(color=c, label=t) for c, t in zip(COLORES, textos)]
    fig.legend(handles=leyenda, loc="outside lower center", ncol=4,
               frameon=False, fontsize=8)
    return fig


def _vaciar(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            _vaciar(item.layout())
            item.layout().deleteLater()


def graficar_mapa_inclinometro(widget_a, widget_b, datos, fecha_base, titulo_a, titulo_b):
    fechas = sorted({d[1] for d in datos})
    profundidades = sorted({abs(d[2]) for d in datos})

    for widget, columna, titulo in ((widget_a, 3, titulo_a), (widget_b, 4, titulo_b)):
        layout = widget.layout() or QVBoxLayout(widget)
        _vaciar(layout)
        matriz = calcular_velocidad(datos, columna, fecha_base, fechas, profundidades)
        canvas = FigureCanvasQTAgg(crear_figura(matriz, fechas, profundidades, titulo))
        layout.addWidget(canvas, 1)
        layout.addWidget(NavigationToolbar2QT(canvas, widget))