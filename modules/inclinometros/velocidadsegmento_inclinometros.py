"""Velocidad de cada segmento del inclinómetro desde la fecha base (mm/día)."""
import numpy as np
from matplotlib.figure import Figure
from modules.inclinometros.mapacalor_inclinometros import calcular_velocidad as formula_mapa

VERDE = "#aedaae"
BARRA = "#1f2a44"



def calcular_velocidad(datos, columna, fecha_base):
    """acumulado / (fecha activa - fecha base), en mm/día, conservando el signo."""
    if not datos:
        return None
    fin = max(d[1] for d in datos)          # última lectura marcada
    dias = (fin - fecha_base).total_seconds() / 86400.0
    if dias <= 0:
        return None

    valores = {abs(d[2]): d[columna] for d in datos if d[1] == fin}
    profundidades = sorted(valores)
    velocidades = [valores[p] / dias for p in profundidades]
    return profundidades, velocidades, fecha_base, fin


def crear_figura(profundidades, velocidades, ini, fin, titulo, elevacion, limite):
    prof = np.array(profundidades, dtype=float)
    paso = np.min(np.diff(prof)) if len(prof) > 1 else 0.5

    fig = Figure(figsize=(6, 7), dpi=100, facecolor="white", layout="constrained")
    ax = fig.add_subplot(111)
    ax.barh(prof, velocidades, height=paso * 0.6, color=BARRA)
    ax.axvline(0, color=BARRA, linewidth=0.6)
    ax.set_xlim(-limite, limite)
    ax.set_ylim(0, prof.max() + paso)                   # 0 abajo, 0.5 es la primera barra
    ax.set_yticks(np.arange(0, prof.max() + paso, 4))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.1f}")
    ax.tick_params(labelsize=8)
    for borde in ax.spines.values():
        borde.set_visible(False)

    fig.suptitle(titulo, fontsize=10, fontweight="bold")
    ax.set_title(f"{ini:%d/%m/%Y} a {fin:%d/%m/%Y}", fontsize=8, color="gray")
    ax.set_xlabel("velocidad del segmento desde la base  (mm/día)", fontsize=8)
    ax.set_ylabel("Profundidad (m)", fontsize=8)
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


def graficar_velocidad_segmento(widget_a, widget_b, datos, fecha_base, nombre, elevacion):
    """Eje A a la izquierda y B a la derecha. Devuelve False si faltan lecturas."""
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
    from PySide6.QtWidgets import QVBoxLayout

    res_a = calcular_velocidad(datos, 3, fecha_base)
    res_b = calcular_velocidad(datos, 4, fecha_base)
    if not res_a or not res_b:
        return False
    # Misma escala en ambos ejes, mínimo ±0.01 mm/día
    limite = max(0.01, 1.1 * max(abs(v) for v in res_a[1] + res_b[1]))

    for widget, res, eje in ((widget_a, res_a, "A"), (widget_b, res_b, "B")):
        layout = widget.layout() or QVBoxLayout(widget)
        _vaciar(layout)
        canvas = FigureCanvasQTAgg(
            crear_figura(*res, f"{nombre} · Eje {eje}", elevacion, limite))
        layout.addWidget(canvas, 1)
        layout.addWidget(NavigationToolbar2QT(canvas, widget))
    return True