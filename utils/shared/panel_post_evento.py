"""Variación de nivel post evento: una sola gráfica y barra de iconos de matplotlib.

Fecha del evento = fecha inicial elegida con el calendario de la vista.
Si el rango es el de por defecto, se comparan las dos últimas lecturas.
"""
from datetime import datetime, date

from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from PySide6.QtCore import Qt, QDate, QTime
from PySide6.QtWidgets import (QTimeEdit, QApplication, QCalendarWidget, QDialog, QDialogButtonBox,
                               QHBoxLayout, QInputDialog, QLabel, QPushButton,
                               QVBoxLayout, QWidget)
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPen

from controllers.PiezometroController import PiezometroController
from modules.empresa.softwareconfiguracion import SoftwareConfiguracion
from utils.common.alertas import mostrar_mensaje
from utils.common.metodosGenerales import MetodosGenerales
from utils.shared.calculostendencias import CalculosTendencias
from utils.shared.graficaDesplazamientoVelocidad import limpiar_widget
from utils.shared.personalizacion import Personalizacion

# Columnas de las filas que devuelve PiezometroController
COL_NOMBRE, COL_FECHA = 1, 2
COL_NF = {True: 8, False: 5}  # True = cuerda vibrante, False = Casagrande
BANDAS = [(0.0005, "#ABD9AB"), (0.001, "#F7F7DF"), (0.0015, "#FDFDAE"), (0.002, "#FFD699")]  # m/d
NOMBRE_PANEL = "panel_post_evento"

# Opciones de los botones superiores (se conservan al redibujar)
_estado = {}


def _reiniciar_estado(idproyecto):
    _estado.clear()
    _estado.update(proyecto=idproyecto, bandas=True, tendencia=False, limite=None,
                   limpieza={}, evento=None)
_reiniciar_estado(None)


def a_fecha(valor):
    if hasattr(valor, "toPython"):  # QDate / QDateTime
        valor = valor.toPython()
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, date):
        return datetime(valor.year, valor.month, valor.day)
    texto = str(valor).strip()
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
                    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            pass
    raise ValueError(f"Formato de fecha no reconocido: {texto}")


def calcular(datos, col, evento, fin):
    """{nombre: (variación m/d, tendencia m/d o None)}
    (lectura después - lectura del evento) / (fecha y hora después - fecha y hora del evento)
    """
    series = {}
    for fila in datos:
        if fila[col] not in (None, ""):
            series.setdefault(str(fila[COL_NOMBRE]), []).append(
                (a_fecha(fila[COL_FECHA]), float(fila[col])))

    resultado = {}
    for nombre, lecturas in series.items():
        lecturas = sorted(l for l in lecturas if l[0].date() <= fin.date())
        if len(lecturas) < 2:
            continue
        if evento is None:  # sin fecha elegida: dos últimas lecturas
            i = len(lecturas) - 2
        else:
            previas = [k for k, (f, _) in enumerate(lecturas) if f <= evento]
            if not previas:
                continue
            i = previas[-1]     # última lectura hasta la hora del evento
        if i + 1 >= len(lecturas):
            continue                # no hay lectura posterior
        (f0, n0), (f1, n1) = lecturas[i], lecturas[i + 1]
        dias = (f1 - f0).total_seconds() / 86400
        if dias <= 0:
            continue
        print(f"{nombre}\n  antes:   {f0}  NF={n0}\n  después: {f1}  NF={n1}\n"
              f"  días={dias:.4f}  variación={(n1 - n0) / dias * 1000:+.4f} mm/d")
        tramo = lecturas if evento is None else lecturas[i:]
        resultado[nombre] = ((n1 - n0) / dias, _pendiente(tramo))
    return resultado


def _pendiente(lecturas):
    """Pendiente por mínimos cuadrados, en m/d."""
    if len(lecturas) < 2:
        return None
    x = [(f - lecturas[0][0]).total_seconds() / 86400 for f, _ in lecturas]
    y = [n for _, n in lecturas]
    mx, my = sum(x) / len(x), sum(y) / len(y)
    den = sum((a - mx) ** 2 for a in x)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / den if den else None


def crear_figura(valores, factor, unidad):
    """Una sola gráfica con todos los piezómetros. factor convierte m/d a la unidad."""
    n = len(valores)
    fig = Figure(figsize=(8, max(3.0, 1.4 + 0.45 * n)), dpi=100,
                 facecolor="white", layout="constrained")
    ax = fig.add_subplot()
    datos = [(nom, v * factor, None if t is None else t * factor)
             for nom, (v, t) in valores.items()]
    todos = [abs(v) for _, v, _ in datos]
    if _estado["tendencia"]:
        todos += [abs(t) for _, _, t in datos if t is not None]
    limite = _estado["limite"] or max([BANDAS[-1][0] * factor] + [m * 1.1 for m in todos])

    if _estado["bandas"]:
        inferior = 0
        for superior, color in BANDAS:
            sup = superior * factor
            ax.axvspan(inferior, sup, color=color, lw=0)
            ax.axvspan(-sup, -inferior, color=color, lw=0)
            inferior = sup

    ax.axvline(0, color="#333333", lw=0.8)
    for i, (nombre, v, t) in enumerate(datos):
        ax.plot(v, i, marker="|", ms=18, mew=2, color="black")
        derecha = v <= limite * 0.4
        ax.annotate(f"{v:+.2f} {unidad}", (v, i), xytext=(6 if derecha else -6, 0),
                    textcoords="offset points", va="center",
                    ha="left" if derecha else "right", fontsize=8.5)
        if _estado["tendencia"] and t is not None:
            ax.plot(t, i, marker="D", ms=6, color="#C00000",
                    label="Tendencia" if "Tendencia" not in ax.get_legend_handles_labels()[1] else None)

    if ax.get_legend_handles_labels()[0]:
        ax.legend(loc="lower right", fontsize=8)

    ax.set_xlim(-limite, limite)
    ax.set_ylim(n - 0.5, -0.5)
    ax.set_yticks(range(n), [d[0] for d in datos], fontsize=9)
    ax.set_xlabel(f"Variación ({unidad})", fontweight="bold")
    titulo = "Variación de nivel piezométrico post evento"
    if _estado["evento"]:
        titulo += f"\nEvento: {_estado['evento']:%d/%m/%Y %H:%M}"
    ax.set_title(titulo, fontweight="bold", fontsize=11)
    ax.tick_params(length=0)
    for borde in ax.spines.values():
        borde.set_visible(False)
    return fig


class BarraIconos(NavigationToolbar2QT):
    """Barra estándar de matplotlib más el botón Copiar."""

    def __init__(self, canvas, parent):
        super().__init__(canvas, parent, coordinates=False)
        pix = QPixmap(24, 24)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setPen(QPen(self.palette().windowText().color(), 2))
        p.drawRect(3, 3, 12, 14)
        p.drawRect(9, 8, 12, 14)
        p.end()
        boton = self.addAction(QIcon(pix), "Copiar")
        boton.setToolTip("Copiar gráfica al portapapeles")
        boton.triggered.connect(lambda: QApplication.clipboard().setPixmap(canvas.grab()))


def quitar_panel(widget):
    panel = widget.findChild(QWidget, NOMBRE_PANEL, Qt.FindDirectChildrenOnly)
    if panel is not None:
        panel.setObjectName("")
        panel.hide()
        panel.setParent(None)
        panel.deleteLater()
    # volver a mostrar lo que se ocultó de la gráfica normal
    for hijo in widget.children():
        if isinstance(hijo, QWidget) and hijo.property("oculto_post_evento"):
            hijo.setProperty("oculto_post_evento", False)
            hijo.show()

def elegir_fecha(panel):
    dialogo = QDialog(panel)
    dialogo.setWindowTitle("Escoja fecha del evento")
    calendario = QCalendarWidget()
    calendario.setStyleSheet("""
        QWidget#qt_calendar_navigationbar { background: white; }
        QCalendarWidget QToolButton {
            color: black; background: transparent; border: none;
            padding: 4px 8px; min-width: 24px; font-weight: bold;
        }
        QCalendarWidget QToolButton:hover { background: #E5F1FB; }
        QCalendarWidget QSpinBox { color: black; background: white; min-width: 70px; }
        QCalendarWidget QMenu { color: black; background: white; }
        QCalendarWidget QMenu::item:selected { color: white; background: #0078D7; }
    """)
    calendario.setMaximumDate(QDate.currentDate())
    evento = _estado["evento"]
    if evento:
        calendario.setSelectedDate(QDate(evento.year, evento.month, evento.day))
    calendario.activated.connect(lambda _: dialogo.accept())  # doble clic

    botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    botones.accepted.connect(dialogo.accept)
    botones.rejected.connect(dialogo.reject)
    hora = QTimeEdit()
    hora.setDisplayFormat("HH:mm")
    if evento:
        hora.setTime(QTime(evento.hour, evento.minute))
    fila_hora = QHBoxLayout()
    fila_hora.addWidget(QLabel("Hora del evento:"))
    fila_hora.addWidget(hora, 1)

    caja = QVBoxLayout(dialogo)
    caja.addWidget(calendario)
    caja.addLayout(fila_hora)
    caja.addWidget(botones)

    if dialogo.exec() != QDialog.Accepted:
        return
    t = hora.time()
    _estado["evento"] = a_fecha(calendario.selectedDate()).replace(
        hour=t.hour(), minute=t.minute())
    try:
        mostrar_en_widget(*panel.argumentos)
    except Exception as error:
        mostrar_mensaje("Variación de nivel", str(error), "advertencia")

def mostrar_en_widget(widget, idproyecto, nameproyecto, grupos):
    if _estado["proyecto"] != idproyecto:
        _reiniciar_estado(idproyecto)
    limpiar_widget(widget)
    quitar_panel(widget)

    factor = 1000      # los cálculos salen en m/d
    unidad = "mm/d"

    # Juntar todas las regiones por tipo de piezómetro
    por_tipo = {}
    for _region, marcados, es_cuerda, ini, fin in grupos:
        por_tipo.setdefault(es_cuerda, (ini, fin, []))[2].extend(marcados)

    filtrado = SoftwareConfiguracion.obtenerDataSoftware()[16]
    desde, hasta = MetodosGenerales.obtenerRangoFechas(3650)
    evento = _estado["evento"]
    valores = {}
    for es_cuerda, (_ini, _fin, marcados) in por_tipo.items():
        controlador = (PiezometroController.ctrlCalcularPiezometrosCuerda if es_cuerda
                       else PiezometroController.ctrlCalcularPiezometrosCasaGrande)
        datos = controlador(idproyecto, marcados, desde, hasta, filtrado, 1)
        if not datos:
            continue
        if es_cuerda in _estado["limpieza"]:
            metodo, equipos = _estado["limpieza"][es_cuerda]
            funcion = {"Limpieza Automática": CalculosTendencias.limpiezaAutomaticaSaltos,
                       "Limpieza Manual": CalculosTendencias.limpiezaManualSaltos,
                       "Ajustar Gráfico": CalculosTendencias.ajustarCalculoSaltos}[metodo]
            datos = funcion(datos, equipos, 0, COL_NF[es_cuerda])
        valores.update(calcular(datos, COL_NF[es_cuerda], evento, a_fecha(hasta)))

    panel = QWidget()
    panel.setObjectName(NOMBRE_PANEL)
    panel.grupos = por_tipo
    panel.argumentos = (widget, idproyecto, nameproyecto, grupos)
    caja_panel = QVBoxLayout(panel)
    caja_panel.setContentsMargins(0, 0, 0, 0)

    fila = QHBoxLayout()
    fila.addWidget(QLabel("Escoja fecha del evento:"))
    boton_fecha = QPushButton(f"{evento:%d/%m/%Y %H:%M}" if evento else "Seleccionar fecha y hora")
    boton_fecha.clicked.connect(lambda: elegir_fecha(panel))
    fila.addWidget(boton_fecha)
    fila.addStretch()
    caja_panel.addLayout(fila)

    caja = QWidget()  # solo la gráfica: es lo que se manda al reporte
    caja.setStyleSheet("background: white;")
    caja_grafica = QVBoxLayout(caja)
    if valores:
        canvas = FigureCanvasQTAgg(crear_figura(valores, factor, unidad))
    else:
        fig = Figure(facecolor="white")
        fig.text(0.5, 0.5, "No hay lecturas antes y después de la fecha del evento",
                 ha="center", va="center")
        canvas = FigureCanvasQTAgg(fig)
    caja_grafica.addWidget(canvas)
    caja_panel.addWidget(caja, 1)                          # primero la gráfica
    caja_panel.addWidget(BarraIconos(canvas, panel))       # después los iconos
    panel.caja = caja if valores else None

    if widget.layout() is None:
        QVBoxLayout(widget)
    # ocultar la gráfica normal para que el panel ocupe todo el espacio
    for hijo in widget.children():
        if isinstance(hijo, QWidget) and not hijo.isWindow() and not hijo.isHidden():
            hijo.setProperty("oculto_post_evento", True)
            hijo.hide()
    widget.layout().addWidget(panel)


def elegir_grafico(widget):
    """(nombre, tipoequipo, caja) para los diálogos de reporte."""
    panel = widget.findChild(QWidget, NOMBRE_PANEL, Qt.FindDirectChildrenOnly)
    if panel is None or panel.caja is None:
        return None
    tipo = "Piezometrocuerda" if True in panel.grupos else "Piezometromanual"
    return "General", tipo, panel.caja


def accion(widget, nombre):
    """Botones superiores: 'umbral', 'tendencia', 'ejes' o 'limpieza'."""
    panel = widget.findChild(QWidget, NOMBRE_PANEL, Qt.FindDirectChildrenOnly)
    if panel is None:
        return
    if nombre == "umbral":
        _estado["bandas"] = not _estado["bandas"]
    elif nombre == "tendencia":
        _estado["tendencia"] = not _estado["tendencia"]
    elif nombre == "ejes":
        valor, ok = QInputDialog.getDouble(
            widget, "Ejes", "Límite del eje (±), en la unidad mostrada. 0 = automático:",
            _estado["limite"] or 0, 0, 1000000, 4)
        if not ok:
            return
        _estado["limite"] = valor or None
    elif nombre == "limpieza":
        for es_cuerda, (_ini, _fin, marcados) in panel.grupos.items():
            ok, metodo, equipos = Personalizacion.dialogoLimpiezaRuidoEquipos(marcados)
            if ok:
                _estado["limpieza"][es_cuerda] = (metodo, equipos)
            else:
                _estado["limpieza"].pop(es_cuerda, None)
    try:
        mostrar_en_widget(*panel.argumentos)
    except Exception as error:
        mostrar_mensaje("Variación de nivel", str(error), "advertencia")