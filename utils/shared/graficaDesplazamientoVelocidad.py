import gc
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import matplotlib.patches as mpatches
import matplotlib.dates as mdates
import locale
from datetime import datetime
from PySide6.QtGui import Qt, QCursor
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QDialog, QWidget,
                               QCheckBox, QSizePolicy, QApplication, QMenu, QMessageBox)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from utils.common.customToolbar import CustomToolbar 
from matplotlib.dates import DateFormatter
from utils.common.alertas import mostrar_mensaje
from utils.shared.calculostendencias import CalculosTendencias
from controllers.ConfiguracionController import ConfiguracionController
from modules.empresa.softwareconfiguracion import SoftwareConfiguracion
from controllers.PrismaController import PrismaController
from controllers.PiezometroController import PiezometroController
from controllers.CeldaController import CeldaController
from controllers.EventosController import EventosController
from views.EventosDialog import EventosDialog
from matplotlib.offsetbox import DrawingArea, TextArea, HPacker, VPacker, AnchoredOffsetbox
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.transforms import Bbox
from matplotlib.collections import PathCollection
from matplotlib.collections import PathCollection, LineCollection
from controllers.VoladuraController import VoladuraController

# Configurar el idioma de las fechas a español
try:
    # Intento para Windows
    locale.setlocale(locale.LC_TIME, 'spanish')
except:
    try:
        # Intento para Linux / Mac
        locale.setlocale(locale.LC_TIME, 'es_ES.UTF-8')
    except:
        # Si falla, se quedará en inglés por defecto
        print("No se pudo configurar el idioma español, se usará el predeterminado.")
        
# ============================================================
# CONFIGURACIÓN GLOBAL DE SUAVIZADO
# False = líneas rectas (comportamiento original)
# True  = curvas suavizadas tipo Excel/ECharts
# ============================================================
SUAVIZADO_TENSION = 0.2  # 0.0=recto, 0.5=máximo suavizado

def suavizar_con_bezier(x_num, y_num, tension=0.2):
    """
    Suaviza una línea usando curvas de Bézier cúbicas.
    """
    x = np.asarray(x_num, dtype=float)
    y = np.asarray(y_num, dtype=float)

    # --- Limpieza robusta ---
    mask = np.isfinite(x) & np.isfinite(y)
    x = x[mask]
    y = y[mask]
    n = len(x)

    # Mínimo 3 puntos para suavizar (con 2 es una recta de todas formas)
    if n < 3:
        return x, y

    PASOS = 30  # Puntos por segmento bézier
    x_out = []
    y_out = []

    for i in range(n - 1):
        x0, y0 = x[i],   y[i]       # Punto real inicio
        x3, y3 = x[i+1], y[i+1]     # Punto real fin

        # Punto de control 1 (salida desde x0,y0)
        # Usa el punto anterior para calcular la tangente
        if i == 0:
            cp1x = x0 + (x3 - x0) * tension
            cp1y = y0 + (y3 - y0) * tension
        else:
            x_prev, y_prev = x[i-1], y[i-1]
            cp1x = x0 + (x3 - x_prev) * tension
            cp1y = y0 + (y3 - y_prev) * tension

        # Punto de control 2 (entrada hacia x3,y3)
        # Usa el punto siguiente para calcular la tangente
        if i == n - 2:
            cp2x = x3 - (x3 - x0) * tension
            cp2y = y3 - (y3 - y0) * tension
        else:
            x_next, y_next = x[i+2], y[i+2]
            cp2x = x3 - (x_next - x0) * tension
            cp2y = y3 - (y_next - y0) * tension

        # Curva Bézier cúbica paramétrica
        # endpoint=True solo en el último segmento para no duplicar puntos
        es_ultimo = (i == n - 2)
        t = np.linspace(0, 1, PASOS, endpoint=es_ultimo)

        bx = ((1-t)**3 * x0 +
              3*(1-t)**2 * t * cp1x +
              3*(1-t)    * t**2 * cp2x +
              t**3 * x3)

        by = ((1-t)**3 * y0 +
              3*(1-t)**2 * t * cp1y +
              3*(1-t)    * t**2 * cp2y +
              t**3 * y3)

        x_out.append(bx)
        y_out.append(by)

    return np.concatenate(x_out), np.concatenate(y_out)


def _x_a_numerico(x_data, tiempo):
    """
    Convierte x_data al formato float que necesita suavizar_con_bezier.
    Para tiempo=FECHA convierte fechas a número matplotlib.
    Para otros modos simplemente castea a float.
    """
    x_arr = np.asarray(x_data)
    if tiempo == "FECHA":
        try:
            if hasattr(x_arr, 'dtype'):
                if np.issubdtype(x_arr.dtype, np.datetime64) or x_arr.dtype == object:
                    return mdates.date2num(x_arr)
            return x_arr.astype(float)
        except Exception:
            return x_arr.astype(float)
    else:
        return x_arr.astype(float)

def configurar_evento_leyenda(canvas, legend, handles):
    """
    Configura click-to-toggle en una leyenda estándar de matplotlib (ax.legend()).
    SOLO FUNCIONA PARA TDR
    """
    leg_handles = getattr(legend, 'legend_handles', None) or legend.legendHandles
    leg_texts = legend.get_texts()

    mapa_toggle = {}
    for leg_handle, leg_text, orig_handle in zip(leg_handles, leg_texts, handles):
        leg_handle.set_picker(10)
        leg_text.set_picker(True)
        # Guardamos el trío completo bajo AMBAS claves (ícono y texto)
        mapa_toggle[leg_handle] = (orig_handle, leg_handle, leg_text)
        mapa_toggle[leg_text] = (orig_handle, leg_handle, leg_text)

    def _set_visible_generico(artista, estado):
        if hasattr(artista, 'set_visible'):
            artista.set_visible(estado)
        if hasattr(artista, 'patches'):  # BarContainer
            for patch in artista.patches:
                patch.set_visible(estado)
        if hasattr(artista, '_asociados'):  # capas del suavizado bezier
            for obj in artista._asociados:
                obj.set_visible(estado)

    def on_pick(event):
        artista_evento = event.artist
        if artista_evento not in mapa_toggle:
            return
        orig_handle, leg_handle, leg_text = mapa_toggle[artista_evento]

        if hasattr(orig_handle, 'get_visible'):
            estado_actual = orig_handle.get_visible()
        elif hasattr(orig_handle, 'patches') and len(orig_handle.patches) > 0:
            estado_actual = orig_handle.patches[0].get_visible()
        else:
            estado_actual = True

        nuevo_estado = not estado_actual

        # 1) Ocultar/mostrar en la GRÁFICA
        _set_visible_generico(orig_handle, nuevo_estado)

        # 2) Atenuar/reactivar la entrada de la LEYENDA (ícono + texto)
        alpha_visual = 1.0 if nuevo_estado else 0.3
        leg_handle.set_alpha(alpha_visual)
        leg_text.set_alpha(alpha_visual)

        canvas.draw_idle()

    if hasattr(canvas, '_leyenda_gid'):
        canvas.mpl_disconnect(canvas._leyenda_gid)
    canvas._leyenda_gid = canvas.mpl_connect('pick_event', on_pick)

def mostrar_carga(widget, texto="Cargando ...", forzar_pintado=False):
    """Muestra un aviso flotante (arriba a la derecha) sobre el widget de la gráfica."""
    if widget is None:
        return
    lbl = getattr(widget, 'label_carga', None)
    if lbl is None:
        lbl = QLabel(texto, widget)
        lbl.setStyleSheet("""
            background-color: rgba(0, 0, 0, 180);
            color: white;
            padding: 8px 12px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: bold;
        """)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
        widget.label_carga = lbl
    lbl.setText(texto)
    lbl.adjustSize()
    lbl.move(max(widget.width() - lbl.width() - 15, 0), 15)
    lbl.show()
    lbl.raise_()
    if forzar_pintado:
        from PySide6.QtCore import QEventLoop
        # Repinta ahora, sin procesar clics del usuario (evita reentradas)
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)


def ocultar_carga(widget):
    if widget is None:
        return
    lbl = getattr(widget, 'label_carga', None)
    if lbl is not None:
        lbl.hide()


def etiqueta_tiempo(tiempo):
    """Devuelve el nombre del eje X según la unidad de tiempo seleccionada."""
    return {"FECHA": "Fecha", "DIA": "Día", "HORA": "Hora"}.get(tiempo, "Fecha")

def actualizar_estado_boton_evento(tiempo, btn_add_evento, check_ev_global=None, check_ev_equipo=None):
    """
    Los eventos solo tienen sentido con eje de FECHA.
    En HORA o DIA deshabilita el botón (y lo desmarca si estaba activo).
    """
    permitido = (tiempo == "FECHA")

    if btn_add_evento is not None and _objeto_qt_vivo(btn_add_evento):
        if not permitido and btn_add_evento.isChecked():
            btn_add_evento.setChecked(False)   # sale del modo "agregar evento"
        btn_add_evento.setEnabled(permitido)
        btn_add_evento.setToolTip("" if permitido else "Los eventos solo están disponibles con eje de Fecha")

    for chk in (check_ev_global, check_ev_equipo):
        if chk is not None and _objeto_qt_vivo(chk):
            chk.setEnabled(permitido)

def formatear_x_inspector(valor_x, tiempo):
    """Formatea el valor X del inspector según la unidad de tiempo."""
    if tiempo == "FECHA":
        return mdates.num2date(valor_x).replace(tzinfo=None).strftime('%d/%m/%Y %H:%M')
    elif tiempo == "HORA":
        return f"{valor_x:.2f} h"
    else:  # DIA
        return f"{valor_x:.2f} d"

def buscar_barra_lluvia(barras, event, tol=3):
    """Devuelve (fecha, valor_mm, x_num, altura) si el mouse está sobre una barra de lluvia."""
    patches = getattr(barras, 'patches', None)
    if not patches or not patches[0].get_visible():
        return None
    for p in patches:
        h = float(p.get_height())
        if h <= 0:
            continue
        bb = p.get_window_extent()
        if (bb.x0 - tol) <= event.x <= (bb.x1 + tol) and bb.y0 <= event.y <= bb.y1:
            x_num = p.get_x() + p.get_width() / 2
            return mdates.num2date(x_num).replace(tzinfo=None), h, x_num
    return None


def mostrar_inspector_lluvia(ax, ax2, annot, punto_resaltado, barra, tiempo):
    """Muestra el tooltip del inspector para una barra de precipitación."""
    fecha, valor, x_num = barra
    punto_resaltado.set_visible(False)
    # la barra vive en ax2: se pasa su posición a coordenadas de ax (donde está annot)
    px = ax2.transData.transform((x_num, valor))
    xa, ya = ax.transData.inverted().transform(px)
    x_rel, y_rel = ax.transAxes.inverted().transform(px)
    offset_x, offset_y, ha, va = 15, 15, 'left', 'bottom'
    if y_rel > 0.70: va, offset_y = 'top', -15
    if x_rel > 0.65: ha, offset_x = 'right', -15
    annot.xy = (xa, ya)
    annot.xytext = (offset_x, offset_y)
    annot.set_ha(ha)
    annot.set_va(va)
    annot.set_text(f"Precipitación\nFecha: {fecha.strftime('%d/%m/%Y %H:%M')}\nValor: {valor:.1f} mm")
    annot.set_fontsize(9)
    annot.set_color('#333333')
    annot.set_visible(True)
    annot.set_zorder(999)

def configurar_coordenadas_solo_primario(ax, ax2, tiempo, decimales=2):
    """La barra del toolbar muestra solo (x, y) del eje de los equipos,
    sin la segunda coordenada del eje de precipitación."""
    def _fmt_x(x):
        if tiempo == "FECHA":
            return mdates.num2date(x).strftime('%d/%m/%Y')
        return f"{x:.2f}"

    def fmt_primario(x, y):
        return f"(x, y) = ({_fmt_x(x)}, {y:.{decimales}f})"

    def fmt_secundario(x, y):
        # el evento llega al eje de arriba (ax2): se convierte a la escala de ax
        try:
            _, y1 = ax.transData.inverted().transform(ax2.transData.transform((x, y)))
        except Exception:
            y1 = y
        return f"(x, y) = ({_fmt_x(x)}, {y1:.{decimales}f})"

    ax.format_coord = fmt_primario
    if ax2 is not None:
        ax2.format_coord = fmt_secundario
    
def plot_linea_suavizada(ax, x_data, y_data, tiempo, activo=False, **kwargs):
    marker = kwargs.pop('marker', None)
    markersize = kwargs.pop('markersize', 6)
    estilo_linea = kwargs.get('linestyle', '-')
    ancho_linea = kwargs.get('linewidth', plt.rcParams['lines.linewidth'])

    if not activo:
        if marker:
            kwargs['marker'] = marker
            kwargs['markersize'] = markersize
        linea, = ax.plot(x_data, y_data, **kwargs)
        linea._asociados = []
    else:
        # ---- Modo suavizado ----
        x_num = _x_a_numerico(x_data, tiempo)
        y_num = np.asarray(y_data, dtype=float)
        x_s, y_s = suavizar_con_bezier(x_num, y_num, SUAVIZADO_TENSION)

        label = kwargs.pop('label', '_nolegend_')
        objetos_vinculados = []

        kwargs_visual = kwargs.copy()
        kwargs_visual['label'] = '_nolegend_'
        linea_visual, = ax.plot(x_s, y_s, **kwargs_visual)
        color_final = linea_visual.get_color()
        objetos_vinculados.append(linea_visual)

        if marker:
            puntos, = ax.plot(x_data, y_data, marker=marker, markersize=markersize,
                              linestyle='none', color=color_final,
                              zorder=linea_visual.get_zorder() + 1, label='_nolegend_')
            objetos_vinculados.append(puntos)

        # Línea fantasma: lleva los datos reales (hover/clic) y el label
        linea, = ax.plot(x_data, y_data, linestyle='none', marker='none',
                         color=color_final, label=label, alpha=0, zorder=0)
        linea._asociados = objetos_vinculados

    # Estilo REAL, para que la leyenda no dependa del suavizado
    linea._estilo_puro = estilo_linea
    linea._ancho = ancho_linea
    linea._marcador = marker
    linea._markersize = markersize
    return linea

def _obtener_visible(handle):
    if hasattr(handle, 'get_visible'):
        return handle.get_visible()
    patches = getattr(handle, 'patches', None)   # BarContainer
    if patches:
        return patches[0].get_visible()
    return True


def _fijar_visible(handle, estado):
    if hasattr(handle, 'set_visible'):
        handle.set_visible(estado)
    for p in getattr(handle, 'patches', []):     # BarContainer
        p.set_visible(estado)
    for obj in getattr(handle, '_asociados', []):  # capas del suavizado
        obj.set_visible(estado)
    f = getattr(handle, '_refrescar_lluvia', None)
    if f:
        f()


def _atenuar_entrada(visuales, visible):
    """Atenúa/reactiva ícono, puntito y texto de una entrada."""
    for a in visuales:
        base = getattr(a, '_alpha_base', None)
        if base is None:
            base = 0.7 if isinstance(a, Rectangle) else 1.0
        a.set_alpha(base if visible else 0.3 * base)


def _crear_icono_leyenda(handle, ancho=26, alto=14):
    """Devuelve (DrawingArea, lista_de_artistas_visuales). No depende del suavizado."""
    da = DrawingArea(ancho, alto, 0, 0)
    visuales = []

    if isinstance(handle, Line2D):
        color = handle.get_color()
        estilo = getattr(handle, '_estilo_puro', None) or handle.get_linestyle()
        if estilo in (None, '', ' ', 'None', 'none'):
            estilo = '-'
        grosor = getattr(handle, '_ancho', None) or handle.get_linewidth()
        marcador = getattr(handle, '_marcador', None)
        if marcador in (None, '', ' ', 'None', 'none'):
            marcador = handle.get_marker()
        if marcador in (None, '', ' ', 'None', 'none'):
            marcador = None
        tam = getattr(handle, '_markersize', None) or handle.get_markersize()

        rayita = Line2D([1, ancho - 1], [alto / 2, alto / 2], color=color,
                        linestyle=estilo, linewidth=max(grosor, 1.2))
        da.add_artist(rayita)
        visuales.append(rayita)

        if marcador is not None:
            punto = Line2D([ancho / 2], [alto / 2], color=color, linestyle='none',
                           marker=marcador, markersize=min(max(tam, 4), 7),
                           markeredgecolor=color)
            da.add_artist(punto)
            visuales.append(punto)

    elif isinstance(handle, PathCollection): # scatter (Punto Inicial / Final)
        fc = handle.get_facecolor()
        color = fc[0] if len(fc) else 'black'
        punto = Line2D([ancho / 2], [alto / 2], color=color, linestyle='none',
                       marker='o', markersize=6, markeredgecolor='white',
                       markeredgewidth=0.6)
        da.add_artist(punto)
        visuales.append(punto)

    elif isinstance(handle, LineCollection): # voladuras
        ec = handle.get_edgecolor()
        color = ec[0] if len(ec) else 'red'
        rect = Rectangle((1, 2), ancho - 2, alto - 4, facecolor=color, edgecolor='none')
        rect._alpha_base = 1.0
        da.add_artist(rect)
        visuales.append(rect)

    else: # barras / parche de lluvia
        patches = getattr(handle, 'patches', None)
        fuente_color = patches[0] if patches else handle
        fc = fuente_color.get_facecolor() if hasattr(fuente_color, 'get_facecolor') else (0, 1, 1, 1)
        alpha_real = fuente_color.get_alpha() if hasattr(fuente_color, 'get_alpha') else None
        if alpha_real is None:
            alpha_real = fc[3] if len(fc) == 4 else 1.0

        rect = Rectangle((1, 1), ancho - 2, alto - 2, facecolor=fc[:3], edgecolor='none')
        rect._alpha_base = alpha_real
        rect.set_alpha(alpha_real)
        da.add_artist(rect)
        visuales.append(rect)

    return da, visuales


def _medir_ancho_texto(ax, texto, fontsize, fuente, renderer):
    obj = ax.text(0, 0, texto, fontproperties={'family': fuente, 'size': fontsize})
    ancho = obj.get_window_extent(renderer).width
    obj.remove()
    return ancho

def _crear_texto_info(texto, fuente, leyendazise):
    """Entrada de texto simple (sin ícono, no clickeable) para Total/Activas/Ocultas."""
    return TextArea(texto, textprops=dict(size=leyendazise, family=fuente, weight='bold'))

def construir_leyenda_flujo(ax, canvas, figure, lineas, barras_pluviometro, fuente, leyendazise, extras=None):
    canvas.draw()
    renderer = canvas.get_renderer()

    handles = list(lineas)
    if barras_pluviometro is not None:
        handles.append(barras_pluviometro)
    if extras:
        handles.extend(extras)

    dpi_scale = figure.dpi / 72.0
    ANCHO_ICONO = 15
    SEP_ICONO_TEXTO = 3
    SEP_ENTRADAS = 10
    ancho_icono_px = ANCHO_ICONO * dpi_scale
    sep_icono_texto_px = SEP_ICONO_TEXTO * dpi_scale
    sep_entradas_px = SEP_ENTRADAS * dpi_scale

    anchos, labels = [], []
    for h in handles:
        label = h.get_label() if hasattr(h, 'get_label') else ''
        if h is barras_pluviometro and (not label or label.startswith('_')):
            label = "Precipitación"
        ancho_texto = _medir_ancho_texto(ax, label, leyendazise, fuente, renderer)
        anchos.append(ancho_icono_px + sep_icono_texto_px + ancho_texto)
        labels.append(label)

    MARGEN_SEGURIDAD = 5
    ancho_disponible = ax.get_window_extent(renderer).width - MARGEN_SEGURIDAD

    filas_idx, fila_actual, ancho_fila = [], [], 0
    for i, ancho_entrada in enumerate(anchos):
        ancho_con_nueva = ancho_fila + ancho_entrada + (sep_entradas_px if fila_actual else 0)
        if fila_actual and ancho_con_nueva > ancho_disponible:
            filas_idx.append(fila_actual)
            fila_actual, ancho_fila = [i], ancho_entrada
        else:
            fila_actual.append(i)
            ancho_fila = ancho_con_nueva
    if fila_actual:
        filas_idx.append(fila_actual)

    entradas_info = []
    filas_boxes = []

    for fila in filas_idx:
        cajas = []
        for i in fila:
            handle = handles[i]
            icono_da, visuales = _crear_icono_leyenda(handle, ancho=ANCHO_ICONO)
            texto_area = TextArea(labels[i], textprops=dict(size=leyendazise, family=fuente))
            visuales.append(texto_area.get_children()[0])

            # El estado sale del handle real: sobrevive a los redibujados (resize)
            _atenuar_entrada(visuales, _obtener_visible(handle))

            cajas.append(HPacker(children=[icono_da, texto_area], align="center",
                                 pad=0, sep=SEP_ICONO_TEXTO))
            entradas_info.append({'icono': icono_da, 'texto': texto_area,
                                  'handle': handle, 'visuales': visuales})

        filas_boxes.append(HPacker(children=cajas, align="center", pad=0, sep=SEP_ENTRADAS))

    leyenda_box = VPacker(children=filas_boxes, align="center", pad=2, sep=6)
    anchored = AnchoredOffsetbox(loc='upper center', child=leyenda_box,
                                 bbox_to_anchor=(0.5, 0), bbox_transform=ax.transAxes,
                                 frameon=False, pad=0, borderpad=0)
    ax.add_artist(anchored)
    return anchored, entradas_info

def actualizar_leyenda_flujo(ax, canvas, figure, lineas, barras_pluviometro,
                             fuente, leyendazise, left=0.10, right=0.90, extras=None):
    """Reconstruye la leyenda y acomoda márgenes. Común a todas las gráficas."""
    f_lluvia = getattr(barras_pluviometro, '_refrescar_lluvia', None)
    if f_lluvia:
        f_lluvia()

    try:
        anterior = getattr(ax, '_leyenda_flujo', None)
        if anterior is not None:
            try:
                anterior.remove()
            except Exception:
                pass

        anchored, entradas = construir_leyenda_flujo(
            ax, canvas, figure, lineas, barras_pluviometro, fuente, leyendazise, extras)
        ax._leyenda_flujo = anchored
        ax._leyenda_entradas = entradas

        renderer = canvas.get_renderer()
        canvas.draw()

        legend_height = anchored.get_window_extent(renderer).height / figure.bbox.height
        padding = 0.06
        TOP_MARGIN_FIJO = 0.92
        MIN_ALTO_GRAFICA = 0.25
        MAX_BOTTOM = 1 - MIN_ALTO_GRAFICA - 0.05

        top_margin = TOP_MARGIN_FIJO
        bottom_margin = min(0.12 + legend_height + padding, MAX_BOTTOM)
        if bottom_margin >= top_margin:
            bottom_margin = MAX_BOTTOM
            top_margin = MIN_ALTO_GRAFICA + 0.05

        figure.subplots_adjust(bottom=bottom_margin, top=top_margin, left=left, right=right)
        canvas.draw()

        xlabel_bbox = ax.xaxis.label.get_window_extent(renderer=renderer)
        xlabel_bottom = xlabel_bbox.transformed(ax.transAxes.inverted()).y0
        anchored.set_bbox_to_anchor((0.5, xlabel_bottom), ax.transAxes)
        canvas.draw()   # deja fijas las posiciones que usa el clic
    except Exception:
        import traceback
        traceback.print_exc()
        figure.subplots_adjust(bottom=0.30, top=0.85, left=left, right=right)
        canvas.draw()


def procesar_click_leyenda(ax, canvas, event):
    """Devuelve True si el clic cayó en una entrada de la leyenda (y la alterna)."""
    if event.button != 1 or event.x is None or event.y is None:
        return False
    entradas = getattr(ax, '_leyenda_entradas', None)
    if not entradas:
        return False
    try:
        renderer = canvas.get_renderer()
    except Exception:
        return False

    TOL = 3  # px de tolerancia alrededor de ícono + texto
    for e in entradas:
        try:
            b = Bbox.union([e['icono'].get_window_extent(renderer),
                            e['texto'].get_window_extent(renderer)])
        except Exception:
            continue
        if (b.x0 - TOL <= event.x <= b.x1 + TOL) and (b.y0 - TOL <= event.y <= b.y1 + TOL):
            nuevo = not _obtener_visible(e['handle'])
            _fijar_visible(e['handle'], nuevo)
            _atenuar_entrada(e['visuales'], nuevo)
            canvas.draw_idle()
            return True
    return False


def configurar_evento_leyenda_flujo(canvas, mapa_toggle, on_toggle_callback=None):
    def on_pick(event):
        artista = event.artist
        if artista not in mapa_toggle:
            return
        handle, asociados, grupo_visual = mapa_toggle[artista]
        nuevo_estado = not handle.get_visible()
        handle.set_visible(nuevo_estado)
        for obj in asociados:
            obj.set_visible(nuevo_estado)

        alpha_visual = 1.0 if nuevo_estado else 0.3
        for artista_grupo in grupo_visual:
            artista_grupo.set_alpha(alpha_visual)

        if on_toggle_callback:
            on_toggle_callback()
        else:
            canvas.draw_idle()

    if hasattr(canvas, '_leyenda_gid'):
        canvas.mpl_disconnect(canvas._leyenda_gid)
    canvas._leyenda_gid = canvas.mpl_connect('pick_event', on_pick)

def configurar_evento_leyenda(canvas, legend, handles, on_toggle_callback=None, offset=0):
    """
    Configura click-to-toggle en una leyenda estándar de matplotlib (ax.legend()).
    `offset`: cuántas entradas iniciales de la leyenda NO son clickeables
              (por ejemplo, las de Total/Activas/Ocultas).
    `on_toggle_callback`: si se pasa (normalmente `actualizar_leyenda`), se llama
              después de cada click para reconstruir la leyenda y refrescar contadores.
    """
    leg_handles_full = getattr(legend, 'legend_handles', None) or legend.legendHandles
    leg_texts_full = legend.get_texts()

    leg_handles = leg_handles_full[offset:]
    leg_texts = leg_texts_full[offset:]

    mapa_toggle = {}
    for leg_handle, leg_text, orig_handle in zip(leg_handles, leg_texts, handles):
        leg_handle.set_picker(10)
        leg_text.set_picker(True)
        mapa_toggle[leg_handle] = (orig_handle, leg_handle, leg_text)
        mapa_toggle[leg_text] = (orig_handle, leg_handle, leg_text)

        # --- NUEVO: si la línea real ya estaba oculta, la entrada nace en plomo ---
        visible_actual = orig_handle.get_visible() if hasattr(orig_handle, 'get_visible') else True
        if not visible_actual:
            leg_handle.set_alpha(0.3)
            leg_text.set_alpha(0.3)
        # ---------------------------------------------------------------------------

    def _set_visible_generico(artista, estado):
        if hasattr(artista, 'set_visible'):
            artista.set_visible(estado)
        if hasattr(artista, 'patches'):
            for patch in artista.patches:
                patch.set_visible(estado)
        if hasattr(artista, '_asociados'):
            for obj in artista._asociados:
                obj.set_visible(estado)

    def on_pick(event):
        artista_evento = event.artist
        if artista_evento not in mapa_toggle:
            return
        orig_handle, leg_handle, leg_text = mapa_toggle[artista_evento]

        if hasattr(orig_handle, 'get_visible'):
            estado_actual = orig_handle.get_visible()
        elif hasattr(orig_handle, 'patches') and len(orig_handle.patches) > 0:
            estado_actual = orig_handle.patches[0].get_visible()
        else:
            estado_actual = True

        nuevo_estado = not estado_actual
        _set_visible_generico(orig_handle, nuevo_estado)

        if on_toggle_callback:
            on_toggle_callback()   # reconstruye leyenda -> recalcula Total/Activas/Ocultas
        else:
            alpha_visual = 1.0 if nuevo_estado else 0.3
            leg_handle.set_alpha(alpha_visual)
            leg_text.set_alpha(alpha_visual)
            canvas.draw_idle()


    if hasattr(canvas, '_leyenda_gid'):
        canvas.mpl_disconnect(canvas._leyenda_gid)
    canvas._leyenda_gid = canvas.mpl_connect('pick_event', on_pick)

# ============================================================
# EVENTOS GLOBALES (Rompen clausuras para evitar fugas de memoria)
# ============================================================
def on_resize_global(event):
    canvas = event.canvas
    func = getattr(canvas, 'actualizar_leyenda_func', None)
    if func:
        func()

def on_hover_global(event):
    canvas = event.canvas
    if not getattr(canvas, 'config_actual', None):
        return
    
    cfg = canvas.config_actual
    ax = cfg['ax']
    ax2 = cfg.get('ax2')
    etiquesize = cfg['etiquesize']
    tiempo = cfg['tiempo']
    
    annot = cfg['annot']
    punto_resaltado = cfg['punto_resaltado']
    marcador_evento = cfg['marcador_evento']
    label_evento = cfg['label_evento']
    linea_fantasma = cfg['linea_fantasma']
    equipo_detectado = cfg['equipo_detectado']
    objetos_eventos = cfg['objetos_eventos']
    ev_globales = cfg['ev_globales']
    ev_especificos = cfg['ev_especificos']
    nombre_a_id = cfg['nombre_a_id']
    
    btn_add_evento = cfg.get('btn_add_evento')
    check_inspector = cfg.get('check_inspector')
    
    lineas = canvas.lineas_actuales
    df = canvas.df_actual
    
    axes_validos = [a for a in (ax, ax2) if a is not None]
    if event.inaxes not in axes_validos:
        if annot.get_visible(): annot.set_visible(False)
        if punto_resaltado.get_visible(): punto_resaltado.set_visible(False)
        if linea_fantasma.get_visible(): linea_fantasma.set_visible(False)
        if marcador_evento.get_visible(): marcador_evento.set_visible(False)
        if label_evento.get_visible(): label_evento.set_visible(False)
        canvas.draw_idle()
        return
    
    if btn_add_evento and btn_add_evento.isChecked() and tiempo == "FECHA":
        annot.set_visible(False)
        punto_resaltado.set_visible(False)
        linea_fantasma.set_xdata([event.xdata])
        linea_fantasma.set_visible(True)
        
        min_dist = 40
        cercano = None
        xlim, ylim = ax.get_xlim(), ax.get_ylim()
        
        for line in lineas:
            if not line.get_visible():
                continue
            x_data, y_data = line.get_data()
            if tiempo == "FECHA":
                try:
                    if hasattr(x_data, 'dtype') and (x_data.dtype == 'object' or np.issubdtype(x_data.dtype, np.datetime64)):
                        x_data = mdates.date2num(x_data)
                except:
                    continue
            
            mask = ((x_data >= xlim[0]) & (x_data <= xlim[1]) &
                    (y_data >= ylim[0]) & (y_data <= ylim[1]))
            if not np.any(mask):
                continue
            
            puntos_px = ax.transData.transform(np.column_stack([x_data[mask], y_data[mask]]))
            mouse = np.array([event.x, event.y])
            dists = np.sqrt(np.sum((puntos_px - mouse) ** 2, axis=1))
            
            if len(dists) > 0:
                idx = np.argmin(dists)
                if dists[idx] < min_dist:
                    min_dist = dists[idx]
                    cercano = (x_data[mask][idx], y_data[mask][idx], line.get_label())
        
        if cercano:
            fx, fy, nombre = cercano
            marcador_evento.set_data([fx], [fy])
            marcador_evento.set_visible(True)
            label_evento.xy = (fx, fy)
            label_evento.set_text(nombre)
            label_evento.set_visible(True)
            equipo_detectado['id'] = nombre_a_id.get(nombre)
            equipo_detectado['nombre'] = nombre
        else:
            marcador_evento.set_visible(False)
            label_evento.set_visible(False)
            equipo_detectado['id'] = None
            equipo_detectado['nombre'] = None
        
        canvas.draw_idle()
        return
    
    # MODO INSPECTOR
    linea_fantasma.set_visible(False)
    marcador_evento.set_visible(False)
    label_evento.set_visible(False)
    
    if not check_inspector or not check_inspector.isChecked():
        return
    
    min_distancia = 30
    punto_encontrado = None
    xlim = ax.get_xlim()
    ylim = ax.get_ylim()
    
    for line in lineas:
        if not line.get_visible(): continue
        x_data, y_data = line.get_data()
        if tiempo == "FECHA":
            try:
                if hasattr(x_data, 'dtype') and (x_data.dtype == 'object' or np.issubdtype(x_data.dtype, np.datetime64)):
                    x_data = mdates.date2num(x_data)
            except Exception: continue
        
        mask = (x_data >= xlim[0]) & (x_data <= xlim[1]) & (y_data >= ylim[0]) & (y_data <= ylim[1])
        if not np.any(mask): continue
        
        puntos_pixel = ax.transData.transform(np.column_stack([x_data[mask], y_data[mask]]))
        mouse_pos = np.array([event.x, event.y])
        distancias = np.sqrt(np.sum((puntos_pixel - mouse_pos)**2, axis=1))
        
        if len(distancias) > 0:
            idx_min = np.argmin(distancias)
            if distancias[idx_min] < min_distancia:
                min_distancia = distancias[idx_min]
                punto_encontrado = (x_data[mask][idx_min], y_data[mask][idx_min], line.get_label())
    
    if punto_encontrado:
        fecha_num, lectura_val, label_equipo = punto_encontrado
        punto_resaltado.set_data([fecha_num], [lectura_val])
        punto_resaltado.set_visible(True)
        
        punto_pixel = ax.transData.transform((fecha_num, lectura_val))
        x_rel, y_rel = ax.transAxes.inverted().transform(punto_pixel)
        offset_x, offset_y = 15, 15
        ha, va = 'left', 'bottom'
        if y_rel > 0.70: va, offset_y = 'top', -15
        if x_rel > 0.65: ha, offset_x = 'right', -15
        
        annot.xy = (fecha_num, lectura_val)
        annot.xytext = (offset_x, offset_y)
        annot.set_ha(ha)
        annot.set_va(va)
        
        str_x = formatear_x_inspector(fecha_num, tiempo)
        annot.set_text(f"{label_equipo}\n{etiqueta_tiempo(tiempo)}: {str_x}\nLectura: {lectura_val:.3f}")
        annot.set_fontsize(9)
        annot.set_color('#333333')
        annot.set_visible(True)
        annot.set_zorder(999)
        canvas.draw_idle()
    else:
        barra = None
        if tiempo == "FECHA" and ax2 is not None:
            barra = buscar_barra_lluvia(cfg.get('barras_pluviometro'), event)
        if barra:
            mostrar_inspector_lluvia(ax, ax2, annot, punto_resaltado, barra, tiempo)
            canvas.draw_idle()
        elif annot.get_visible():
            annot.set_visible(False)
            punto_resaltado.set_visible(False)
            canvas.draw_idle()

def on_click_global(event):
    canvas = event.canvas
    if not getattr(canvas, 'config_actual', None):
        return
    
    cfg = canvas.config_actual
    ax = cfg['ax']
    ax2 = cfg.get('ax2')
    etiquesize = cfg['etiquesize']
    idproyecto = cfg['idproyecto']
    tipo = cfg['tipo']
    tiempo = cfg['tiempo']
    widget = cfg['widget']
    modulo = cfg['modulo']
    
    annot = cfg['annot']
    punto_resaltado = cfg['punto_resaltado']
    marcador_evento = cfg['marcador_evento']
    label_evento = cfg['label_evento']
    linea_fantasma = cfg['linea_fantasma']
    equipo_detectado = cfg['equipo_detectado']
    objetos_eventos = cfg['objetos_eventos']
    ev_globales = cfg['ev_globales']
    ev_especificos = cfg['ev_especificos']
    nombre_a_id = cfg['nombre_a_id']
    
    btn_add_evento = cfg.get('btn_add_evento')
    
    lineas = canvas.lineas_actuales
    df = canvas.df_actual
    
    # Procesar click en leyenda
    if procesar_click_leyenda(ax, canvas, event):
        return
    
    # CASO A: CREAR EVENTO
    if btn_add_evento and btn_add_evento.isChecked():
        if event.button == 1 and event.inaxes == ax:
            fecha_clic = mdates.num2date(event.xdata).replace(tzinfo=None)
            eq_id = equipo_detectado.get('id')
            eq_nombre = equipo_detectado.get('nombre')
            dialog = EventosDialog(widget, fecha_clic, idproyecto, "PRISMA", eq_id, eq_nombre)
            if dialog.exec():
                datos = dialog.obtener_datos()
                exito = EventosController.ctrlCrearEvento(
                    idproyecto, datos['fecha'], datos['descripcion'], datos['color'],
                    datos['alcance'], "PRISMA", datos['id_instrumento']
                )
                if exito:
                    fecha_num_click = mdates.date2num(datos['fecha'])
                    nueva_linea = ax.axvline(x=datos['fecha'], color=datos['color'],
                                             linestyle='--', linewidth=1.5, alpha=0.7)
                    desc_full = datos['descripcion']
                    texto_safe = (desc_full[:20] + '..') if len(desc_full) > 20 else desc_full
                    nuevo_texto = ax.annotate(
                        texto_safe,
                        xy=(fecha_num_click, 0.96),
                        xycoords=ax.get_xaxis_transform(),
                        xytext=(4, 0), textcoords='offset points',
                        rotation=90, va='top', ha='left',
                        color=datos['color'], fontsize=7, fontweight='bold',
                        annotation_clip=True, clip_on=True
                    )
                    nueva_linea._id_evento = exito
                    nueva_linea._texto = nuevo_texto
                    nuevo_texto._id_evento = exito
                    if datos['alcance'] == 'GLOBAL':
                        ev_globales.extend([nueva_linea, nuevo_texto])
                    else:
                        ev_especificos.extend([nueva_linea, nuevo_texto])
                    objetos_eventos.extend([nueva_linea, nuevo_texto])
                    canvas.draw()
                    btn_add_evento.setChecked(False)
                    mostrar_mensaje("Guardado", "Evento agregado.", "informacion")
                else:
                    mostrar_mensaje("Error", "No se pudo guardar el evento.", "error")
            
            marcador_evento.set_visible(False)
            label_evento.set_visible(False)
            linea_fantasma.set_visible(False)
            canvas.draw_idle()
            return
    
    # CASO B: LÓGICA ORIGINAL (Seleccionar / Omitir Lectura)
    current_ax = ax2 if ax2 and ax2.in_axes(event) else ax
    
    if current_ax and current_ax.in_axes(event) and event.xdata is not None and event.ydata is not None:
        for line in lineas:
            contains, _ = line.contains(event)
            if contains:
                label = line.get_label()
                x = mdates.num2date(event.xdata).replace(tzinfo=None)
                y = event.ydata
                line_data = df[df['Equipo'] == label]
                
                if line_data.empty:
                    date = x.strftime('%d/%m/%Y %H:%M:%S')
                    reading = round(y, 3)
                    annotation_text = f"{label}\nFecha: {date}\nLectura: {reading}"
                    tipo_prisma = ""
                else:
                    if line_data['Fecha'].dt.tz is not None:
                        line_data['Fecha'] = line_data['Fecha'].dt.tz_localize(None)
                    data_point = line_data.iloc[(line_data['Fecha'] - x).abs().argmin()]
                    closest_x = data_point['Fecha']
                    closest_y = data_point[tipo]
                    date = closest_x.strftime('%d/%m/%Y %H:%M:%S')
                    reading = round(closest_y, 3)
                    tipo_prisma = data_point['TipoPrisma']
                    annotation_text = f"{label}\nFecha: {date}\nLectura: {reading}"
                
                # Anticlick (Click Derecho)
                if event.button == 3:
                    for text in current_ax.texts:
                        if text not in objetos_eventos:
                            text.set_visible(False)
                    annotation = current_ax.annotate(annotation_text, (x, y),
                                                    textcoords="offset points", xytext=(10, 10),
                                                    ha='left', fontsize=etiquesize,
                                                    bbox=dict(facecolor='yellow', alpha=0.8, edgecolor='none'))
                    annotation.set_visible(True)
                    canvas.draw()
                    break
                
                # Click Izquierdo
                if event.button == 1:
                    if event.guiEvent.modifiers() & Qt.ControlModifier:
                        ctx = getattr(widget, 'contexto_omision', None) or {}
                        nombre_omitir = ctx.get('nombre') or label
                        tipo_omitir = ctx.get('tipo') or tipo_prisma
                        procesar_datos_console(widget, idproyecto, nombre_omitir, date, reading, tipo_omitir)
                    else:
                        for text in current_ax.texts:
                            if text not in objetos_eventos:
                                text.set_visible(False)
                        canvas.draw()
                    return

def refrescar_tras_omitir(widget):
    """Redibuja la gráfica luego de omitir una lectura, fuera del handler de clic."""
    callback = getattr(widget, 'callback_refresco', None)
    if callback:
        QTimer.singleShot(0, callback)


def procesar_datos_console(widget, id_proyecto, label, date, reading, tipo_prisma):
    date_obj = datetime.strptime(date, '%d/%m/%Y %H:%M:%S')
    formatted_date = date_obj.strftime('%Y-%m-%d %H:%M:%S')

    dialog = ModalDialog(widget, label, date, reading)
    if dialog.exec() != QDialog.Accepted:
        return False

    respuesta = PrismaController.ctrlOmitirLecturaPrisma(id_proyecto, label, formatted_date, tipo_prisma)
    if not respuesta:
        mostrar_mensaje("Error", "No se encontró la lectura para omitir.", "error")
        return False

    refrescar_tras_omitir(widget)
    return True

class ModalDialog(QDialog):
    def __init__(self, parent, label, date, reading):  # Añadir parent
        super().__init__(parent, Qt.Window)  # Usar Qt.Window
        self.setWindowTitle("Omitir Lectura")
        self.resize(300, 150)

        layout = QVBoxLayout()

        # Añadir etiquetas con la información
        self.label_info = QLabel(f"Equipo: {label}")
        self.date_info = QLabel(f"Fecha: {date}")
        self.reading_info = QLabel(f"Lectura: {reading}")

        layout.addWidget(self.label_info)
        layout.addWidget(self.date_info)
        layout.addWidget(self.reading_info)

        # Añadir botones
        button_layout = QHBoxLayout()
        self.accept_button = QPushButton("Aceptar")
        self.cancel_button = QPushButton("Cancelar")

        button_layout.addWidget(self.accept_button)
        button_layout.addWidget(self.cancel_button)

        layout.addLayout(button_layout)

        self.setLayout(layout)

        # Conectar botones a sus respectivas funciones
        self.accept_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)

def _objeto_qt_vivo(obj):
    """True si el objeto C++ de Qt sigue existiendo."""
    if obj is None:
        return False
    try:
        from shiboken6 import isValid
        return isValid(obj)
    except Exception:
        return False


def _olvidar_canvas_muerto(widget):
    """Si otro limpiador destruyó el canvas, olvida todas las referencias."""
    if getattr(widget, 'mpl_canvas', None) is not None and not _objeto_qt_vivo(widget.mpl_canvas):
        for attr in ('mpl_canvas', 'mpl_figure', 'mpl_ax', 'mpl_ax2', 'toolbar',
                     'toolbar_container', 'label_total', 'check_inspector',
                     'btn_add_evento', 'check_ev_global', 'check_ev_equipo',
                     '_tb', '_handlers', 'label_carga'):
            if hasattr(widget, attr):
                setattr(widget, attr, None)


def _llamar_handler_canvas(event, nombre):
    f = getattr(event.canvas, nombre, None)
    if f:
        f(event)


def _despachar_toolbar(widget, nombre, valor):
    f = (getattr(widget, '_handlers', None) or {}).get(nombre)
    if f:
        f(valor)


def obtener_canvas_persistente(widget, modo="completo", total=0):
    """
    Crea figura/canvas/toolbar la primera vez y los reutiliza después.
    modo: "completo" (inspector + eventos + total), "inspector" o "simple".
    Devuelve (figure, canvas, ax, tb) con tb = dict de controles del toolbar.
    """
    from matplotlib.figure import Figure

    _olvidar_canvas_muerto(widget)
    # ---------- REUTILIZAR ----------
    if getattr(widget, 'mpl_canvas', None) is not None:
        figure, canvas, ax = widget.mpl_figure, widget.mpl_canvas, widget.mpl_ax
        if hasattr(widget, 'mpl_ax2'):
            try:
                figure.delaxes(widget.mpl_ax2)
            except Exception:
                pass
            try:
                del widget.mpl_ax2
            except Exception:
                pass
        ax.clear()
        ax.set_frame_on(True)
        ax.set_axis_on()
        ax._leyenda_flujo = None
        ax._leyenda_entradas = None
        figure.subplots_adjust(bottom=0.1, top=0.9, left=0.1, right=0.9)
        tb = getattr(widget, '_tb', {})
        if _objeto_qt_vivo(tb.get('label_total')):
            tb['label_total'].setText(f"Total: {total}")
        try:
            tb['toolbar'].update()   # reinicia el historial de zoom/home
        except Exception:
            pass
        return figure, canvas, ax, tb

    # ---------- CREAR (primera vez) ----------
    limpiar_widget(widget)   # widget sin canvas persistente: limpieza completa
    figure = Figure(figsize=(5, 4), dpi=100)
    canvas = FigureCanvas(figure)
    ax = figure.add_subplot(111)
    widget.mpl_figure, widget.mpl_canvas, widget.mpl_ax = figure, canvas, ax

    layout = widget.layout()
    if layout is None:
        layout = QVBoxLayout(widget)
        widget.setLayout(layout)
    canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    layout.addWidget(canvas)

    toolbar_container = QWidget()
    widget.toolbar_container = toolbar_container
    toolbar_layout = QHBoxLayout(toolbar_container)
    toolbar_layout.setContentsMargins(0, 0, 0, 0)
    widget.toolbar = CustomToolbar(canvas, widget)
    toolbar_layout.addWidget(widget.toolbar)
    tb = {'toolbar': widget.toolbar, 'label_total': None}

    if modo in ("completo", "inspector"):
        if modo == "completo":
            label_total = QLabel(f"Total: {total}")
            label_total.setStyleSheet("font-size: 12px; margin-left: 8px; font-weight: bold; color: #333;")
            toolbar_layout.addWidget(label_total)
            tb['label_total'] = label_total
        check_inspector = QCheckBox("Inspector de Datos")
        check_inspector.setStyleSheet("font-size: 12px; margin-left: 10px; font-weight: bold;")
        check_inspector.setChecked(bool(widget.property("estado_inspector")))
        check_inspector.toggled.connect(lambda checked: widget.setProperty("estado_inspector", checked))
        toolbar_layout.addWidget(check_inspector)
        tb['check_inspector'] = check_inspector

    if modo == "completo":
        check_ev_global = QCheckBox("Ev. Globales")
        check_ev_global.setChecked(True)
        check_ev_global.setStyleSheet("font-size: 11px; margin-left: 5px; color: #007bff; font-weight: bold;")
        toolbar_layout.addWidget(check_ev_global)
        check_ev_equipo = QCheckBox("Ev. Equipo")
        check_ev_equipo.setChecked(True)
        check_ev_equipo.setStyleSheet("font-size: 11px; margin-left: 3px; color: #28a745; font-weight: bold;")
        toolbar_layout.addWidget(check_ev_equipo)
        btn_add_evento = QPushButton("+ Evento")
        btn_add_evento.setCheckable(True)
        btn_add_evento.setStyleSheet("""
            QPushButton { font-size: 11px; padding: 4px; background-color: #f0f0f0; border: 1px solid #ccc; border-radius: 3px; }
            QPushButton:checked { background-color: #ffcccc; border: 1px solid red; color: red; font-weight: bold; }
            QPushButton:disabled { background-color: #e0e0e0; color: #999; border: 1px solid #ddd; }
        """)
        toolbar_layout.addWidget(btn_add_evento)
        tb.update({'check_ev_global': check_ev_global, 'check_ev_equipo': check_ev_equipo,
                   'btn_add_evento': btn_add_evento})
        # Conectado UNA sola vez: despacha al handler vigente de cada redibujo
        check_ev_global.toggled.connect(lambda c, w=widget: _despachar_toolbar(w, 'toggle_ev_global', c))
        check_ev_equipo.toggled.connect(lambda c, w=widget: _despachar_toolbar(w, 'toggle_ev_equipo', c))
        btn_add_evento.toggled.connect(lambda c, w=widget: _despachar_toolbar(w, 'on_toggle_add_evento', c))

    toolbar_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    layout.addWidget(toolbar_container)

    # Eventos del canvas: despachadores únicos
    canvas.mpl_connect('resize_event', lambda e: _llamar_handler_canvas(e, '_h_resize'))
    canvas.mpl_connect('button_press_event', lambda e: _llamar_handler_canvas(e, '_h_click'))
    canvas.mpl_connect('motion_notify_event', lambda e: _llamar_handler_canvas(e, '_h_hover'))

    widget._tb = tb
    return figure, canvas, ax, tb


def limpiar_widget(widget):
    """Limpia el canvas respetando el patrón persistente (sin fugas de memoria)"""
    _olvidar_canvas_muerto(widget)
    # Si el canvas ya es persistente, solo limpiar los ejes (no destruir)
    if hasattr(widget, 'mpl_canvas') and widget.mpl_canvas is not None:
        if hasattr(widget, 'mpl_ax'):
            widget.mpl_ax.clear()
        if hasattr(widget, 'mpl_ax2'):
            try:
                widget.mpl_ax2.clear()
                # Eliminar el eje secundario del figure para evitar acumulación
                widget.mpl_figure.delaxes(widget.mpl_ax2)
                del widget.mpl_ax2
            except:
                pass
        if hasattr(widget, 'mpl_figure'):
            widget.mpl_figure.subplots_adjust(bottom=0.1, top=0.9, left=0.1, right=0.9)
        
        # Mostrar mensaje "Sin datos" en el centro del canvas
        widget.mpl_ax.text(0.5, 0.5, 'Sin datos para mostrar', 
                          transform=widget.mpl_ax.transAxes,
                          fontsize=14, color='gray',
                          ha='center', va='center',
                          style='italic')
        widget.mpl_ax.set_xticks([])
        widget.mpl_ax.set_yticks([])
        widget.mpl_ax.set_frame_on(False)
        
        # Invalidar todo el estado ligado a los artistas que ax.clear() acaba de destruir,
        # para que resize/hover/clic no operen sobre objetos muertos
        canvas_p = widget.mpl_canvas
        canvas_p.config_actual = None
        canvas_p.actualizar_leyenda_func = None
        canvas_p.lineas_actuales = []
        canvas_p.lineas_principales_actuales = []
        canvas_p.df_actual = None
        canvas_p._h_resize = None
        canvas_p._h_click = None
        canvas_p._h_hover = None
        widget._handlers = {}
        widget.mpl_ax._leyenda_flujo = None
        widget.mpl_ax._leyenda_entradas = None
        if _objeto_qt_vivo(getattr(widget, 'label_total', None)):
            widget.label_total.setText("Total: 0")

        canvas_p.draw()
        return  # No hacer nada más, el canvas persistente se mantiene
    
    # Primera vez o canvas no persistente: limpieza completa
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
    
    # 1. Cierre síncrono de figuras de Matplotlib
    for child in widget.findChildren(FigureCanvas):
        try:
            if hasattr(child, 'figure'):
                plt.close(child.figure)
                child.figure.clear()
        except Exception:
            pass
    
    # 2. Limpieza de Layouts y Sub-Layouts
    if widget.layout() is None:
        layout = QVBoxLayout(widget)
        widget.setLayout(layout)
    else:
        layout = widget.layout()
        while layout.count():
            item = layout.takeAt(0)
            widget_to_remove = item.widget()
            if widget_to_remove is not None:
                widget_to_remove.hide()
                widget_to_remove.setParent(None)
                widget_to_remove.deleteLater()
            else:
                sub_layout = item.layout()
                if sub_layout is not None:
                    while sub_layout.count():
                        sub_item = sub_layout.takeAt(0)
                        sub_widget = sub_item.widget()
                        if sub_widget is not None:
                            sub_widget.hide()
                            sub_widget.deleteLater()
    
    # 3. Limpieza de atributos dinámicos
    for attr in ["toolbar", "toolbar_container", "boton_siguiente", "boton_anterior"]:
        if hasattr(widget, attr):
            obj = getattr(widget, attr)
            if obj is not None:
                try:
                    if hasattr(obj, 'hide'): obj.hide()
                    obj.deleteLater()
                except Exception:
                    pass
                setattr(widget, attr, None)
    
    # 4. Forzar liberación de memoria
    gc.collect()

def dibujar_eventos(ax, id_proyecto, tipo_inst, instrumentos_dict, fecha_inicio, fecha_fin):
    globales = []
    especificos = []
    ids_list = list(instrumentos_dict.keys()) if instrumentos_dict else []
    
    try:
        lista_eventos = EventosController.ctrlObtenerEventos(
            id_proyecto, tipo_inst, ids_list, fecha_inicio, fecha_fin
        )
    except:
        return [], []
    
    if not lista_eventos:
        return [], []

    for evento in lista_eventos:
        id_ev, fecha_ev, desc, color, alcance, id_inst_evento = evento
        
        if isinstance(fecha_ev, str):
            try:
                fecha_ev = datetime.strptime(fecha_ev, '%Y-%m-%d %H:%M:%S')
            except:
                continue
        
        fecha_num = mdates.date2num(fecha_ev)
        estilo_linea = '--' if alcance == 'GLOBAL' else '-.'
        
        linea = ax.axvline(x=fecha_ev, color=color, linestyle=estilo_linea, 
                           linewidth=1.5, alpha=0.7)
        
        texto_desc = (desc[:20] + '..') if len(desc) > 20 else desc
        
        anotacion = ax.annotate(
            texto_desc,
            xy=(fecha_num, 0.96),
            xycoords=ax.get_xaxis_transform(),
            xytext=(4, 0),
            textcoords='offset points',
            rotation=90,
            va='top',
            ha='left',
            color=color,
            fontsize=7,
            fontweight='bold',
            annotation_clip=True,
            clip_on=True
        )
        linea._id_evento = id_ev
        linea._texto = anotacion
        anotacion._id_evento = id_ev
        if alcance == 'GLOBAL':
            globales.extend([linea, anotacion])
        else:
            especificos.extend([linea, anotacion])

    return globales, especificos

def dibujar_voladuras(ax, voladura_data, tiempo, idproyecto=None,
                      alto_def=0.05, grosor_def=2.5, color_def='#ff0000',
                      fecha_inicio=None, fecha_fin=None):
    """Devuelve la lista de LineCollection (una por voladura, con su estilo guardado)."""
    if not voladura_data or tiempo != "FECHA":
        return []
    try:
        estilos = VoladuraController.ctrlObtenerEstilosVoladuras(idproyecto) if idproyecto else {}
    except Exception:
        estilos = {}

    grupos = {}
    for r in voladura_data:
        if str(r[6]) == 'Activo':
            f = pd.to_datetime(r[2])
            if fecha_inicio is not None and (f < fecha_inicio or f > fecha_fin):
                continue
            grupos.setdefault(str(r[1]), []).append(r[2])

    cols = []
    for nombre, fechas in grupos.items():
        grosor, alto, color = estilos.get(nombre, (grosor_def, alto_def, color_def))
        x = mdates.date2num(pd.to_datetime(fechas).to_pydatetime())
        segmentos = [[(xi, 0), (xi, alto)] for xi in x]
        col = LineCollection(segmentos, colors=color, linewidths=grosor,
                             transform=ax.get_xaxis_transform(), zorder=4,
                             label='_nolegend_')          # <-- ya no lleva el nombre
        ax.add_collection(col, autolim=False)
        col._nombre_voladura = nombre                     # por si lo necesitas luego
        cols.append(col)

    if not cols:
        return []

    # Handle único: la primera colección representa a "Voladuras" en la leyenda
    # y controla (oculta/muestra) a todas las demás.
    principal = cols[0]
    principal.set_label("Voladura")
    principal._asociados = cols[1:]
    return [principal]

def registrar_handlers_eventos(widget, canvas, ev_globales, ev_especificos,
                               marcador_evento, label_evento, linea_fantasma,
                               check_ev_global, check_ev_equipo):
    """Registra los handlers del toolbar y aplica el estado actual de los checks."""
    def toggle_ev_global(checked):
        for obj in ev_globales:
            try: obj.set_visible(checked)
            except Exception: pass
        canvas.draw_idle()

    def toggle_ev_equipo(checked):
        for obj in ev_especificos:
            try: obj.set_visible(checked)
            except Exception: pass
        canvas.draw_idle()

    def on_toggle_add_evento(checked):
        if not checked:
            marcador_evento.set_visible(False)
            label_evento.set_visible(False)
            linea_fantasma.set_visible(False)
            canvas.draw_idle()

    widget._handlers = {
        'toggle_ev_global': toggle_ev_global,
        'toggle_ev_equipo': toggle_ev_equipo,
        'on_toggle_add_evento': on_toggle_add_evento,
    }
    for obj in ev_globales:
        obj.set_visible(check_ev_global.isChecked())
    for obj in ev_especificos:
        obj.set_visible(check_ev_equipo.isChecked())

def configurar_lluvia_dinamica(ax, ax2, barras, ancho_px=4, sep_min_px=20, fontsize=8, mostrar_valor=True):
    """
    - Barras delgadas: ancho fijo en píxeles (se recalcula con zoom/pan/resize),
      nunca mayor al ancho original (espaciado real entre lecturas).
    - Etiquetas (mm): solo las de barras visibles en el rango actual y separadas
      al menos 'sep_min_px' píxeles (si chocan, gana la de mayor valor).
    Devuelve la lista de textos para meterla en objetos_eventos.
    """
    if barras is None or not hasattr(barras, 'patches'):
        return []

    invertido = ax2.yaxis_inverted()
    patches = list(barras.patches)
    if not patches:
        return []

    centros = np.array([p.get_x() + p.get_width() / 2 for p in patches], dtype=float)
    alturas = np.array([float(p.get_height()) for p in patches], dtype=float)
    ancho_max = max(float(patches[0].get_width()), 1e-9)   # ancho original (calcular_ancho_barras)

    for p in patches:
        p.set_linewidth(0)

    # Una etiqueta por barra con valor > 0; su visibilidad se decide en refrescar()
    textos, idx_textos = [], []
    if mostrar_valor:
        for i, (c, h) in enumerate(zip(centros, alturas)):
            if not np.isfinite(h) or h <= 0:
                continue
            t = ax2.annotate(
                f"{h:.1f}", xy=(c, h),
                xytext=(0, -3 if invertido else 3), textcoords='offset points',
                ha='center', va='top' if invertido else 'bottom',
                fontsize=fontsize, color='black', zorder=50,
                annotation_clip=True)
            t.set_visible(False)
            textos.append(t)
            idx_textos.append(i)

    def refrescar(*_):
        try:
            x0, x1 = ax2.get_xlim()
            if x0 > x1:
                x0, x1 = x1, x0
            ancho_ax_px = ax.get_window_extent().width
            if ancho_ax_px <= 0 or x1 <= x0:
                return
            dpp = (x1 - x0) / ancho_ax_px            # días por píxel

            # 1) Ancho delgado: ~ancho_px px, sin pasar del original, mínimo ~1 px
            w = max(min(ancho_px * dpp, ancho_max), 1.2 * dpp)
            for p, c in zip(patches, centros):
                p.set_width(w)
                p.set_x(c - w / 2)

            # 2) Etiquetas: visibles en el rango, ordenadas por valor y separadas
            barras_visibles = patches[0].get_visible()
            candidatos = []
            if barras_visibles:
                for t, i in zip(textos, idx_textos):
                    if x0 <= centros[i] <= x1:
                        candidatos.append((alturas[i], i, t))
                candidatos.sort(key=lambda k: k[0], reverse=True)

            elegidos_px = []
            mostrar = set()
            for h, i, t in candidatos:
                px = (centros[i] - x0) / dpp
                if all(abs(px - q) >= sep_min_px for q in elegidos_px):
                    elegidos_px.append(px)
                    mostrar.add(t)
            for t in textos:
                t.set_visible(t in mostrar)
        except Exception:
            import traceback
            traceback.print_exc()

    # Reconectar (ax.twinx comparte x; el zoom puede emitirse desde cualquiera de los dos)
    for eje in (ax, ax2):
        cid = getattr(eje, '_cid_lluvia', None)
        if cid is not None:
            try:
                eje.callbacks.disconnect(cid)
            except Exception:
                pass
        eje._cid_lluvia = eje.callbacks.connect('xlim_changed', refrescar)

    barras._asociados = textos
    barras._refrescar_lluvia = refrescar
    refrescar()
    return textos

def calcular_ancho_barras(fechas, factor=0.8):
    """
    Ancho de barra (en días, unidad de matplotlib para fechas) basado en el
    espaciado típico entre lecturas, no en el rango total.
    Así cada lectura queda como barra independiente sin solaparse.
    """
    f = pd.to_datetime(pd.Series(fechas)).sort_values().drop_duplicates()
    if len(f) < 2:
        return 0.8
    dif = f.diff().dropna().dt.total_seconds() / 86400.0   # en días
    dif = dif[dif > 0]
    if dif.empty:
        return 0.8
    return float(dif.median()) * factor

def generar_ticks_precipitacion(rango_max, intervalo, min_etiquetas=5):
    """
    Genera los ticks del eje de precipitación respetando 3 reglas:
    1. Nunca supera rango_max (a diferencia de np.arange(0, max+intervalo, intervalo))
    2. Muestra los múltiplos del intervalo hasta el último que quepa,
       y SIEMPRE agrega rango_max como último tick aunque rompa el patrón.
    3. Si intervalo <= 0, genera automáticamente ~min_etiquetas ticks.
    """
    rango_max = float(rango_max)
    intervalo = float(intervalo) if intervalo else 0.0

    if rango_max <= 0:
        return np.array([0.0])

    if intervalo <= 0:
        # Autogenerar ~5 etiquetas equiespaciadas
        ticks = np.linspace(0, rango_max, min_etiquetas)
    else:
        # arange con stop=rango_max (exclusivo) -> nunca pasa del máximo
        ticks = np.arange(0, rango_max, intervalo)
        # Forzar que el máximo real siempre aparezca, aunque no calce con el intervalo
        if not np.isclose(ticks[-1], rango_max):
            ticks = np.append(ticks, rango_max)

    return ticks   

def procesar_grafica(widget, labeltendencia, data, idx_nombre, idx_fecha, idx_lectura, labelejex, labelejey,
                     tipo, medida, tiempo, titulo, idproyecto, modulo, pluviometro_data=None,
                     equipostendencia=None, escala=None, fecha_inicio=None, fecha_fin=None,
                     voladura_data=None):
    ax = None
    ax2 = None
    avisolabels = False
    # Inicializar variables de toolbar (se crean la primera vez, se reusan después)
    check_inspector = getattr(widget, 'check_inspector', None)
    btn_add_evento = getattr(widget, 'btn_add_evento', None)
    check_ev_global = getattr(widget, 'check_ev_global', None)
    check_ev_equipo = getattr(widget, 'check_ev_equipo', None)
    # --- CORRECCIÓN SQL SERVER: Validar tipo de dato antes de convertir ---
    if fecha_inicio:
        if isinstance(fecha_inicio, str):
            fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d %H:%M:%S')
    if fecha_fin:
        if isinstance(fecha_fin, str):
            fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d %H:%M:%S')
    
    # ----------------------------------------------------------------------
    # Crear el DataFrame con las columnas necesarias
    df = pd.DataFrame(data, columns=['col_' + str(i) for i in range(len(data[0]))])
    df = df[[df.columns[0], df.columns[idx_nombre], df.columns[2], df.columns[idx_fecha], df.columns[idx_lectura], df.columns[-1]]]
    df.columns = ['Instrumento', 'Equipo', 'Tiempo', 'Fecha', tipo, 'TipoPrisma']
    
    if tiempo == "FECHA":
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        if fecha_inicio is None:
            fecha_inicio = df['Fecha'].min()
            fecha_fin = df['Fecha'].max()
        fecha_inicio = pd.to_datetime(fecha_inicio)
        fecha_fin = pd.to_datetime(fecha_fin)
    else:
        if fecha_inicio is None:
            fecha_inicio = df['Fecha'].min()
            fecha_fin = df['Fecha'].max()
        else:
            val_min_tiempo = df['Tiempo'].min()
            if isinstance(val_min_tiempo, str):
                fechainiproyecto = datetime.strptime(val_min_tiempo, '%Y-%m-%d %H:%M:%S')
            else:
                fechainiproyecto = val_min_tiempo
            if tiempo == "HORA":
                unidtiempo = 24
            else:
                unidtiempo = 1
            difdiasini = fecha_inicio - fechainiproyecto
            fecha_inicio = difdiasini.days * unidtiempo
            difdiasfin = fecha_fin - fechainiproyecto
            fecha_fin = difdiasfin.days * unidtiempo
    
    ejeymin, ejeymax, ejeyprin, ejeysecu, intervalo_dias = 0, 0, 0, 0, 0
    rango_max_lluvia, intervalo_lluvia = 100, 20
    dataeje = ConfiguracionController.ctrlObtenerConfiguracionEje(idproyecto, modulo, tipo)
    if dataeje:
        ejeymin, ejeymax, ejeyprin, ejeysecu = dataeje[4], dataeje[5], dataeje[6], dataeje[7]
        if tiempo == "HORA":
            intervalo_dias = dataeje[8] * 24
        else:
            intervalo_dias = dataeje[8]
        if dataeje[9]:
            rango_max_lluvia = dataeje[9]
        if dataeje[10]:
            intervalo_lluvia = dataeje[10]
    
    if fecha_inicio is None or fecha_fin is None:
        if tiempo == "FECHA":
            fecha_inicio = datetime.now()
            fecha_fin = datetime.now()
        else:
            fecha_inicio = 0.0
            fecha_fin = 0.0
    
    if tiempo == "FECHA":
        total_dias = (fecha_fin - fecha_inicio).days
    else:
        total_dias = (fecha_fin - fecha_inicio)
    
    if intervalo_dias == 0:
        if tiempo == "HORA":
            intervalo_dias = total_dias / 10
        else:
            intervalo_dias = total_dias / 10
    
    # ============================================================
    # PATRÓN PERSISTENTE: Crear canvas solo la primera vez
    # ============================================================
    _olvidar_canvas_muerto(widget)
    if not hasattr(widget, 'mpl_canvas') or widget.mpl_canvas is None:
        # PRIMERA VEZ: Crear figura, canvas y ejes
        from matplotlib.figure import Figure
        figure = Figure(figsize=(5, 4), dpi=100)
        canvas = FigureCanvas(figure)
        ax = figure.add_subplot(111)
        
        # Guardar referencias persistentes en el widget
        widget.mpl_figure = figure
        widget.mpl_canvas = canvas
        widget.mpl_ax = ax
        
        # Configurar layout
        layout = widget.layout()
        if layout is None:
            layout = QVBoxLayout(widget)
            widget.setLayout(layout)
        else:
            # Limpiar layout solo la primera vez
            while layout.count():
                item = layout.takeAt(0)
                w = item.widget()
                if w:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()
        
        canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(canvas)
        
        # Toolbar container
        toolbar_container = QWidget()
        widget.toolbar_container = toolbar_container
        toolbar_layout = QHBoxLayout(toolbar_container)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        widget.toolbar = CustomToolbar(canvas, widget)
        toolbar_layout.addWidget(widget.toolbar)
        
        # Total de equipos
        total_equipos = df['Instrumento'].nunique()
        label_total = QLabel(f"Total: {total_equipos}")
        label_total.setStyleSheet("font-size: 12px; margin-left: 8px; font-weight: bold; color: #333;")
        toolbar_layout.addWidget(label_total)
        widget.label_total = label_total
        
        # Checkboxes y botones
        check_inspector = QCheckBox("Inspector de Datos")
        check_inspector.setStyleSheet("font-size: 12px; margin-left: 10px; font-weight: bold;")
        check_inspector.setChecked(bool(widget.property("estado_inspector")))
        check_inspector.toggled.connect(lambda checked: widget.setProperty("estado_inspector", checked))
        toolbar_layout.addWidget(check_inspector)
        
        check_ev_global = QCheckBox("Ev. Globales")
        check_ev_global.setChecked(True)
        check_ev_global.setStyleSheet("font-size: 11px; margin-left: 5px; color: #007bff; font-weight: bold;")
        toolbar_layout.addWidget(check_ev_global)
        
        check_ev_equipo = QCheckBox("Ev. Equipo")
        check_ev_equipo.setChecked(True)
        check_ev_equipo.setStyleSheet("font-size: 11px; margin-left: 3px; color: #28a745; font-weight: bold;")
        toolbar_layout.addWidget(check_ev_equipo)
        
        btn_add_evento = QPushButton("+ Evento")
        btn_add_evento.setCheckable(True)
        btn_add_evento.setStyleSheet("""
            QPushButton { font-size: 11px; padding: 4px; background-color: #f0f0f0; border: 1px solid #ccc; border-radius: 3px; }
            QPushButton:checked { background-color: #ffcccc; border: 1px solid red; color: red; font-weight: bold; }
            QPushButton:disabled { background-color: #e0e0e0; color: #999; border: 1px solid #ddd; }
        """)
        toolbar_layout.addWidget(btn_add_evento)
                # Guardar referencias para reutilizar en llamadas posteriores
        widget.check_inspector = check_inspector
        widget.btn_add_evento = btn_add_evento
        widget.check_ev_global = check_ev_global
        widget.check_ev_equipo = check_ev_equipo
        check_ev_global.toggled.connect(lambda c, w=widget: _despachar_toolbar(w, 'toggle_ev_global', c))
        check_ev_equipo.toggled.connect(lambda c, w=widget: _despachar_toolbar(w, 'toggle_ev_equipo', c))
        btn_add_evento.toggled.connect(lambda c, w=widget: _despachar_toolbar(w, 'on_toggle_add_evento', c))
        toolbar_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(toolbar_container)
        
        # Conectar eventos GLOBALES (una sola vez)
        canvas.mpl_connect('resize_event', on_resize_global)
        canvas.mpl_connect('button_press_event', on_click_global)
        canvas.mpl_connect('motion_notify_event', on_hover_global)
        
    else:
        # LLAMADAS POSTERIORES: Reutilizar canvas existente
        figure = widget.mpl_figure
        canvas = widget.mpl_canvas
        ax = widget.mpl_ax
        
        # Limpiar contenido anterior (pero mantener el canvas)
        ax.clear()
        # ax.clear() no restablece el marco; limpiar_widget lo apaga en el estado "Sin datos"
        ax.set_frame_on(True)
        ax.set_axis_on()
        
        # Eliminar eje secundario si existe
        if hasattr(widget, 'mpl_ax2'):
            try:
                figure.delaxes(widget.mpl_ax2)
                del widget.mpl_ax2
            except:
                pass
        
        # Resetear márgenes
        figure.subplots_adjust(bottom=0.1, top=0.9, left=0.1, right=0.9)
    
    # ============================================================
    # CONFIGURACIÓN (igual que antes)
    # ============================================================
    config = SoftwareConfiguracion.obtenerDataSoftware()
    SUAVIZADO_ESTADO = True if config[20] == 1 else False
    titulozise, ejezise, etiquesize, leyendazise, vertices = config[0], config[1], config[2], config[3], config[6]
    lineatenden, grosortenden, colortenden, fuente = config[7], config[8], config[9], config[10]
    grosorlinea, grosorvertice, decimales, mostrarlluvia, posicionlluvia = config[12], config[13], config[14], config[17], config[18]
    plt.rcParams['font.family'] = fuente
    
    # ============================================================
    # DIBUJO DE LLUVIA (EJE SECUNDARIO)
    # ============================================================
    barras_pluviometro = None
    if tiempo == "FECHA":
        if pluviometro_data:
            # Con datos: se dibuja en cualquier módulo (incluido ANALISIS)
            idpluvio = str(pluviometro_data[0][0])
            estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idpluvio, 0)
            df_pluviometro = pd.DataFrame(pluviometro_data, columns=['Codigo', 'Fecha', 'Lectura'])
            df_pluviometro['Fecha'] = pd.to_datetime(df_pluviometro['Fecha'])

            if not hasattr(widget, 'mpl_ax2'):
                widget.mpl_ax2 = ax.twinx()
            ax2 = widget.mpl_ax2

            ancho = calcular_ancho_barras(df_pluviometro['Fecha'])
            if estilo:
                if posicionlluvia == 0:
                    ax2.set_ylim(int(estilo[3]), 0)
                else:
                    ax2.set_ylim(0, int(estilo[3]))
                barras_pluviometro = ax2.bar(df_pluviometro['Fecha'], df_pluviometro['Lectura'],
                                             color=estilo[5], width=ancho, label="Precipitación")
                ax2.set_yticks(generar_ticks_precipitacion(int(estilo[3]), int(estilo[4])))
            else:
                if posicionlluvia == 0:
                    ax2.set_ylim(rango_max_lluvia, 0)
                else:
                    ax2.set_ylim(0, rango_max_lluvia)
                barras_pluviometro = ax2.bar(df_pluviometro['Fecha'], df_pluviometro['Lectura'],
                                             color='cyan', width=ancho, alpha=0.5, label="Precipitación")
                ax2.set_yticks(generar_ticks_precipitacion(rango_max_lluvia, intervalo_lluvia))
            ax2.set_ylabel("Precipitación (mm)", fontsize=ejezise, rotation=270, labelpad=15)

        elif modulo != "ANALISIS" and mostrarlluvia == 0:
            # Sin datos: eje vacío, solo en los módulos que lo tenían antes
            if not hasattr(widget, 'mpl_ax2'):
                widget.mpl_ax2 = ax.twinx()
            ax2 = widget.mpl_ax2
            if posicionlluvia == 0:
                ax2.set_ylim(rango_max_lluvia, 0)
            else:
                ax2.set_ylim(0, rango_max_lluvia)
            ax2.set_yticks(generar_ticks_precipitacion(rango_max_lluvia, intervalo_lluvia))
            ax2.axhline(y=0, color='cyan', linestyle='-', linewidth=2, alpha=0.5)
            ax2.set_ylabel("Precipitación (mm)", fontsize=ejezise, rotation=270, labelpad=15)
            barras_pluviometro = mpatches.Patch(color='cyan', alpha=0.5)

    etiquetas_lluvia = []
    if barras_pluviometro is not None and hasattr(barras_pluviometro, 'patches'):
        etiquetas_lluvia = configurar_lluvia_dinamica(
            ax, ax2, barras_pluviometro, fontsize=max(etiquesize - 1, 6), mostrar_valor=(config[24] == 0))

    col_voladuras = dibujar_voladuras(ax, voladura_data, tiempo, idproyecto,
                                        fecha_inicio=fecha_inicio, fecha_fin=fecha_fin)
    extras_leyenda = list(col_voladuras)
        
    # ============================================================
    # DIBUJO DE LÍNEAS Y TENDENCIAS
    # ============================================================
    lineas = []
    lineas_principales = []
    lblecuacion_rcuadrado = ""
    prismasmodulo = {"DESPLAZAMIENTO", "VELOCIDAD", "ANALISIS"}
    equipotipo = 1 if modulo in prismasmodulo else 0
    
    for idinstrumento, datos_equipo in df.groupby('Instrumento'):
        nombreequipo = str(datos_equipo['Equipo'].iloc[0])
        if equipotipo == 1:
            equipo = str(datos_equipo['Equipo'].iloc[0])
        else:
            equipo = idinstrumento
        
        estilo = None
        if str(idinstrumento).isdigit():
            estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idinstrumento, 0)
        if estilo:
            if vertices == 1:
                linea = plot_linea_suavizada(
                    ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                    linestyle=estilo[3], marker='o',
                    markersize=estilo[4] + 4, linewidth=estilo[4],
                    color=estilo[5], label=nombreequipo
                )
            else:
                linea = plot_linea_suavizada(
                    ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                    linestyle=estilo[3], linewidth=estilo[4],
                    color=estilo[5], label=nombreequipo
                )
        else:
            if vertices == 1:
                linea = plot_linea_suavizada(
                    ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                    marker='o', markersize=grosorvertice,
                    linewidth=grosorlinea, label=nombreequipo
                )
            else:
                linea = plot_linea_suavizada(
                    ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                    linewidth=grosorlinea, label=nombreequipo
                )
        
        lineas.append(linea)
        lineas_principales.append(linea)
        
        if equipostendencia:
            for instru, regresion, grado in equipostendencia:
                if str(instru[0]) == str(idinstrumento):
                    if regresion == 'Lineal':
                        lineal = CalculosTendencias.dibujarTendenciaLineal(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, 1, nombreequipo, lineatenden, grosortenden, colortenden)
                        if tiempo != "FECHA":
                            ecualbl = CalculosTendencias.generarEcuacionTendencia(datos_equipo['Fecha'], datos_equipo[tipo], tiempo, 1)
                            lineal.set_label(f"{lineal.get_label()}:  {ecualbl}")
                        lineas.append(lineal)
                    elif regresion == 'Polinómica':
                        polino = CalculosTendencias.dibujarTendenciaLineal(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, grado, nombreequipo, lineatenden, grosortenden, colortenden)
                        if tiempo != "FECHA":
                            ecualbl = CalculosTendencias.generarEcuacionTendencia(datos_equipo['Fecha'], datos_equipo[tipo], tiempo, grado)
                            polino.set_label(f"{polino.get_label()}:  {ecualbl}")
                        lineas.append(polino)
                    elif regresion == 'Media Móvil':
                        media = CalculosTendencias.dibujarMediaMovil(datos_equipo['Fecha'], datos_equipo[tipo], ax, nombreequipo, grado, lineatenden, grosortenden, colortenden)
                        lineas.append(media)
                    elif regresion == 'Logarítmica':
                        logari, ecualbl = CalculosTendencias.dibujarTendenciaLogaritmica(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, nombreequipo, lineatenden, grosortenden, colortenden)
                        if tiempo != "FECHA":
                            logari.set_label(f"{logari.get_label()}:  {ecualbl}")
                        lineas.append(logari)
                    elif regresion == 'Exponencial':
                        exponen, ecualbl = CalculosTendencias.dibujarTendenciaExponencial(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, nombreequipo, lineatenden, grosortenden, colortenden)
                        if exponen:
                            if tiempo != "FECHA":
                                exponen.set_label(f"{exponen.get_label()}:  {ecualbl}")
                            lineas.append(exponen)
                    elif regresion == 'Potencial':
                        potenci, ecualbl = CalculosTendencias.dibujarTendenciaPotencial(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, nombreequipo, lineatenden, grosortenden, colortenden)
                        if potenci:
                            if tiempo != "FECHA":
                                potenci.set_label(f"{potenci.get_label()}:  {ecualbl}")
                            lineas.append(potenci)
    
    if labeltendencia:
        labeltendencia.setText("")
    
    # ============================================================
    # CONFIGURACIÓN DE EJES
    # ============================================================
    ax.set_title(titulo, fontsize=titulozise)
    ax.set_xlabel(labelejex, fontsize=ejezise)
    ax.set_ylabel(labelejey, fontsize=ejezise)
    
    if tiempo == "FECHA":
        if config[21] == 1:
            formato = '%d %b %y\n%H:%M:%S' if config[22] == 1 else '%d/%m/%Y\n%H:%M:%S'
            ax.xaxis.set_major_formatter(mdates.DateFormatter(formato))
        else:
            ax.xaxis.set_major_formatter(DateFormatter('%d/%m/%Y'))
    
    if not escala:
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda val, pos: '{:.{}f}'.format(val, decimales)))
    ax.grid(True, which='both', linestyle='--', linewidth=0.5)
    
    # Cálculo de etiquetas simétricas
    if tiempo == "FECHA":
        num_inicio = mdates.date2num(fecha_inicio)
        num_fin = mdates.date2num(fecha_fin)
        rango_total = num_fin - num_inicio
        intervalo_num = intervalo_dias
    else:
        num_inicio = float(fecha_inicio)
        num_fin = float(fecha_fin)
        rango_total = num_fin - num_inicio
        intervalo_num = intervalo_dias
    
    if intervalo_num <= 0:
        num_etiquetas = 10
    else:
        num_etiquetas = int(rango_total / intervalo_num) + 1
    
    if num_etiquetas > 25:
        avisolabels = True
        num_etiquetas = 15
    elif num_etiquetas < 2:
        num_etiquetas = 2
    
    etiquetas_numericas = np.linspace(num_inicio, num_fin, num_etiquetas)
    ax.set_xticks(etiquetas_numericas)
    
    if escala:
        if escala == 'ESL':
            ax.set_yscale("log", base=10)
            ax.set_xlim([num_inicio, num_fin])
        else:
            ax.set_xscale("log", base=10)
            ax.set_yscale("log", base=10)
    else:
        ax.set_xlim([num_inicio, num_fin])
    
    plt.setp(ax.get_xticklabels(), rotation=90, ha="center", va="top", fontsize=etiquesize)
    plt.setp(ax.get_yticklabels(), fontsize=etiquesize)

    if tiempo == "FECHA" and ax2 is not None:
        plt.setp(ax2.get_yticklabels(), fontsize=etiquesize)

    if ejeymin != 0 or ejeymax != 0:
        if escala is None:
            ax.set_ylim(ejeymin * medida, ejeymax * medida)
            maxejey = (ejeymax * medida) + 0.0001
            if ejeyprin > 0:
                tick_primarios = np.arange(ejeymin * medida, maxejey, ejeyprin * medida)
                if len(tick_primarios) > 1 and len(tick_primarios) < 100:
                    ax.set_yticks(tick_primarios)
                else:
                    avisolabels = True
            if ejeysecu > 0:
                tick_secundarios = np.arange(ejeymin * medida, maxejey, ejeysecu * medida)
                if len(tick_secundarios) > 1 and len(tick_secundarios) < 200:
                    for tick in tick_secundarios:
                        ax.axhline(y=tick, color='gray', linestyle='--', linewidth=0.5)
                else:
                    avisolabels = True
    
    # ============================================================
    # INICIALIZACIÓN HOVER Y EVENTOS
    # ============================================================
    annot = ax.annotate("", xy=(0,0), xytext=(15,15), textcoords="offset points",
                        bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#cccccc", lw=1, alpha=0.95),
                        arrowprops=dict(arrowstyle="-|>", connectionstyle="arc3,rad=0.2", color="#555555", lw=0.8))
    annot.set_visible(False)
    
    punto_resaltado, = ax.plot([], [], 'o', color='#dc3545', markersize=5, markeredgecolor='white', markeredgewidth=1, zorder=10)
    punto_resaltado.set_visible(False)
    
    marcador_evento, = ax.plot([], [], 'D', color='#ff4444', markersize=9,
                                markeredgecolor='white', markeredgewidth=1.5, zorder=11)
    marcador_evento.set_visible(False)
    
    label_evento = ax.annotate("", xy=(0, 0), xytext=(10, -20),
                                textcoords="offset points",
                                bbox=dict(boxstyle="round,pad=0.3", fc="#fff3cd",
                                          ec="#ffc107", lw=1, alpha=0.95),
                                fontsize=9, fontweight='bold', color='#856404',
                                annotation_clip=True)
    label_evento.set_visible(False)
    
    equipo_detectado = {'id': None, 'nombre': None}
    
    linea_fantasma = ax.axvline(x=num_inicio, color='red', linestyle='--', linewidth=1.5, alpha=0.6)
    linea_fantasma.set_visible(False)

    configurar_coordenadas_solo_primario(ax, ax2, tiempo, decimales)
    
    instrumentos_dict = {}
    for idinstrumento, datos_equipo in df.groupby('Instrumento'):
        nombre = str(datos_equipo['Equipo'].iloc[0])
        if modulo in {"DESPLAZAMIENTO", "VELOCIDAD", "ANALISIS"}:
            instrumentos_dict[nombre] = nombre
        else:
            instrumentos_dict[str(idinstrumento)] = nombre
    nombre_a_id = {v: k for k, v in instrumentos_dict.items()}
    
    ev_globales, ev_especificos = dibujar_eventos(ax, idproyecto, "PRISMA", instrumentos_dict, fecha_inicio, fecha_fin)
    objetos_eventos = ev_globales + ev_especificos
    objetos_eventos.extend(etiquetas_lluvia)
    registrar_handlers_eventos(widget, canvas, ev_globales, ev_especificos, marcador_evento, label_evento, linea_fantasma, check_ev_global, check_ev_equipo)

    if _objeto_qt_vivo(getattr(widget, 'label_total', None)):
        widget.label_total.setText(f"Total: {df['Instrumento'].nunique()}")
        actualizar_estado_boton_evento(tiempo, btn_add_evento, check_ev_global, check_ev_equipo)

    # ============================================================
    # GUARDAR ESTADO EN EL CANVAS (para eventos globales)
    # ============================================================
    canvas.df_actual = df
    canvas.lineas_actuales = lineas
    canvas.lineas_principales_actuales = lineas_principales
    canvas.config_actual = {
        'ax': ax,
        'ax2': ax2,
        'etiquesize': etiquesize,
        'idproyecto': idproyecto,
        'tipo': tipo,
        'tiempo': tiempo,
        'widget': widget,
        'modulo': modulo,
        'check_inspector': check_inspector if hasattr(widget, 'toolbar_container') else None,
        'btn_add_evento': btn_add_evento if hasattr(widget, 'toolbar_container') else None,
        'check_ev_global': check_ev_global if hasattr(widget, 'toolbar_container') else None,
        'check_ev_equipo': check_ev_equipo if hasattr(widget, 'toolbar_container') else None,
        'annot': annot,
        'punto_resaltado': punto_resaltado,
        'marcador_evento': marcador_evento,
        'label_evento': label_evento,
        'linea_fantasma': linea_fantasma,
        'equipo_detectado': equipo_detectado,
        'objetos_eventos': objetos_eventos,
        'ev_globales': ev_globales,
        'ev_especificos': ev_especificos,
        'nombre_a_id': nombre_a_id,
        'barras_pluviometro': barras_pluviometro,
    }
    
    # ============================================================
    # LEYENDA Y DIBUJO FINAL
    # ============================================================
    def actualizar_leyenda_local():
        actualizar_leyenda_flujo(ax, canvas, figure, lineas, barras_pluviometro,
                                 fuente, leyendazise, extras=extras_leyenda)
    
    canvas.actualizar_leyenda_func = actualizar_leyenda_local
    actualizar_leyenda_local()
    canvas.draw_idle()
    
    # IMPORTANTE: NO llamar plt.close(figure) - el canvas es persistente
    
    if avisolabels:
        mostrar_mensaje("Ejes", "No se aplica la configuración de ejes.", "advertencia")
        
def procesar_grafica_piezometros(widget, labeltendencia, data, cotasmarcadas, idx_nombre, idx_fecha, idx_lectura, idx_funda, idx_super, labelejex, labelejey, tipo, medida, tiempo, titulo, idproyecto, modulo, pluviometro_data=None, equipostendencia=None, dataterreno=None, fecha_inicio=None, fecha_fin=None, voladura_data=None):    
    ax = None
    ax2 = None
    avisolabels = False
    
    # =========================================================================
    # NUEVO: IDENTIFICACIÓN DEL TIPO DE INSTRUMENTO PARA EVENTOS
    # =========================================================================
    # Mapeo claro entre módulo/tipo y el identificador que se guarda en BD
    def determinar_tipo_instrumento(modulo_actual, tipo_dato, df_datos=None):
        """
        Determina el tipo de instrumento para eventos según el contexto.
        """
        if modulo_actual == "CELDAS" or tipo_dato == "AC":
            return ("CELDA", "Celda")
        
        elif modulo_actual == "PIEZOMETROS" or tipo_dato == "NF":
            if df_datos is not None and 'TipoPiezo' in df_datos.columns:
                tipos_unicos = df_datos['TipoPiezo'].unique()
                
                if len(tipos_unicos) == 1:
                    tipo_piezo_raw = str(tipos_unicos[0]).strip()
                    tipo_piezo = tipo_piezo_raw.upper()
                    
                    # Normalizar: quitar prefijos redundantes
                    tipo_limpio = (tipo_piezo
                                   .replace("PIEZÓMETRO", "")
                                   .replace("PIEZOMETRO", "")
                                   .replace("PIEZO", "")
                                   .replace("_", "")
                                   .replace(" ", "")
                                   .strip())
                    
                    if tipo_limpio in ("CV", "CUERDA", "CUERDAVIBRANTE", "VIBRANTE"):
                        return ("PIEZO_CUERDA", "Piezo Cuerda")
                    elif tipo_limpio in ("CA", "CASAGRANDE", "CASA"):
                        return ("PIEZO_CASAGRANDE", "Piezo Casagrande")
                    elif tipo_limpio in ("MA", "MANUAL", "MAN"):
                        return ("PIEZO_MANUAL", "Piezo Manual")
                    elif tipo_limpio in ("NE", "NEUMATICO", "NEUMATICO"):
                        return ("PIEZO_NEUMATICO", "Piezo Neumático")
                    elif tipo_limpio == "":
                        return ("PIEZOMETRO", "Piezómetro")
                    else:
                        # Fallback: usar solo la parte limpia
                        return (f"PIEZO_{tipo_limpio}", f"Piezo {tipo_limpio.title()}")
                else:
                    return ("PIEZOMETRO", "Piezómetro Mixto")
            
            return ("PIEZOMETRO", "Piezómetro")
        
        else:
            return ("PIEZOMETRO", "Piezómetro")
    # =========================================================================

    # --- CORRECCIÓN SQL SERVER: Validar tipo de dato antes de convertir ---
    if fecha_inicio:
        if isinstance(fecha_inicio, str):
            fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d %H:%M:%S')
    if fecha_fin:
        if isinstance(fecha_fin, str):
            fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d %H:%M:%S')
    # ----------------------------------------------------------------------
    
    # Convertir fechas a datetime y asignar valores por defecto
    ejeymin, ejeymax, ejeyprin, ejeysecu, intervalo_dias = 0, 0, 0, 0, 0
    rango_max_lluvia, intervalo_lluvia = 100, 20
    if data:
        df = pd.DataFrame(data, columns=['col_' + str(i) for i in range(len(data[0]))])
        df = df[[df.columns[0], df.columns[idx_nombre], df.columns[2], df.columns[idx_fecha], df.columns[idx_lectura], df.columns[idx_funda], df.columns[idx_super], df.columns[-2],df.columns[-1]]]
        df.columns = ['Instrumento', 'Equipo', 'Tiempo', 'Fecha', tipo, "Fundacion", "Superficie", "TipoPiezo", "idEquipo"]
        # validar formato filtrado
        if tiempo == "FECHA":
            df['Fecha'] = pd.to_datetime(df['Fecha'])
            if fecha_inicio is None:
                fecha_inicio = df['Fecha'].min()
                fecha_fin = df['Fecha'].max()
            fecha_inicio = pd.to_datetime(fecha_inicio)
            fecha_fin = pd.to_datetime(fecha_fin)
        else:
            df['Fecha'] = df['Fecha'].astype(float)
            if fecha_inicio is None:
                fecha_inicio = df['Fecha'].min()
                fecha_fin = df['Fecha'].max()
            else:
                val_min_tiempo = df['Tiempo'].min()
                if isinstance(val_min_tiempo, str):
                    fechainiproyecto = datetime.strptime(val_min_tiempo, '%Y-%m-%d %H:%M:%S')
                else:
                    fechainiproyecto = val_min_tiempo
                
                if tiempo == "HORA":
                    unidtiempo = 24
                else:
                    unidtiempo = 1
                difdiasini = fecha_inicio - fechainiproyecto
                fecha_inicio = difdiasini.days * unidtiempo
                difdiasfin = fecha_fin - fechainiproyecto
                fecha_fin = difdiasfin.days * unidtiempo
    
    # =========================================================================
    # NUEVO: DETERMINAR TIPO DESPUÉS DE CREAR EL DATAFRAME
    # =========================================================================
    if data:
        tipo_evento, etiqueta_tipo = determinar_tipo_instrumento(modulo, tipo, df)
    else:
        tipo_evento, etiqueta_tipo = determinar_tipo_instrumento(modulo, tipo, None)
    # =========================================================================

    # Ajustar limites de gráficas eje y
    dataeje = ConfiguracionController.ctrlObtenerConfiguracionEje(idproyecto, modulo, tipo)
    if dataeje:
        ejeymin, ejeymax, ejeyprin, ejeysecu = dataeje[4], dataeje[5], dataeje[6], dataeje[7]
        if tiempo == "HORA":
            intervalo_dias = dataeje[8] * 24
        else:
            intervalo_dias = dataeje[8]

        if dataeje[9]:
            rango_max_lluvia = dataeje[9]
        if dataeje[10]:
            intervalo_lluvia = dataeje[10]
    # =========================================================
    # CORRECCIÓN: Validar fecha_inicio y fecha_fin antes de operar
    # =========================================================
    if fecha_inicio is None or fecha_fin is None:
        if tiempo == "FECHA":
            fecha_inicio = datetime.now()
            fecha_fin = datetime.now()
        else:
            fecha_inicio = 0.0
            fecha_fin = 0.0
    # =========================================================
    if tiempo == "FECHA":
        total_dias = (fecha_fin - fecha_inicio).days
    else:
        total_dias = (fecha_fin - fecha_inicio)
        
    if intervalo_dias == 0:
        if tiempo == "HORA":
            intervalo_dias = total_dias / 10
        else:
            intervalo_dias = total_dias / 10

    config = SoftwareConfiguracion.obtenerDataSoftware()
    SUAVIZADO_ESTADO = True if (config[20] == 1 or tipo == 'PP') else False
    titulozise, ejezise, etiquesize, leyendazise, cotasize = config[0], config[1], config[2], config[3], config[4]
    mostrarcota, vertices, lineatenden, grosortenden, colortenden = config[5], config[6], config[7], config[8], config[9]
    fuente, grosorlinea, grosorvertice, decimales = config[10], config[12], config[13], config[14]
    mostrarlluvia, posicionlluvia = config[17], config[18]

    plt.rcParams['font.family'] = fuente
    total_equipos = df['Instrumento'].nunique() if data else 0
    figure, canvas, ax, tb = obtener_canvas_persistente(widget, "completo", total_equipos)
    check_inspector = tb['check_inspector']
    check_ev_global = tb['check_ev_global']
    check_ev_equipo = tb['check_ev_equipo']
    btn_add_evento = tb['btn_add_evento']

    # Configurar eje secundario si hay datos de pluviómetro
    barras_pluviometro = None
    if tiempo == "FECHA":
        if mostrarlluvia == 0:
            if pluviometro_data:
                idpluvio = str(pluviometro_data[0][0])
                estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idpluvio, 0)
                df_pluviometro = pd.DataFrame(pluviometro_data, columns=['Codigo', 'Fecha', 'Lectura'])
                df_pluviometro['Fecha'] = pd.to_datetime(df_pluviometro['Fecha'])
                ax2 = ax.twinx()
                ancho = calcular_ancho_barras(df_pluviometro['Fecha'])
                if estilo:
                    if posicionlluvia == 0:
                        ax2.set_ylim(int(estilo[3]), 0)
                    else:
                        ax2.set_ylim(0, int(estilo[3]))
                    barras_pluviometro = ax2.bar(df_pluviometro['Fecha'], df_pluviometro['Lectura'], color=estilo[5], width=ancho, label="Precipitación")
                    ticks = generar_ticks_precipitacion (int(estilo[3]), int(estilo[4]))
                    ax2.set_yticks(ticks)
                else:
                    if posicionlluvia == 0:
                        ax2.set_ylim(rango_max_lluvia, 0)
                    else:
                        ax2.set_ylim(0, rango_max_lluvia)
                    barras_pluviometro = ax2.bar(df_pluviometro['Fecha'], df_pluviometro['Lectura'], color='cyan', width=ancho, alpha=0.5, label="Precipitación")
                    ticks = generar_ticks_precipitacion (rango_max_lluvia, intervalo_lluvia)
                    ax2.set_yticks(ticks)
                ax2.set_ylabel("Precipitación (mm)", fontsize=ejezise, rotation=270, labelpad=15)
            else:
                if modulo == "PIEZOMETROS":
                    ax2 = ax.twinx()
                    if posicionlluvia == 0:
                        ax2.set_ylim(rango_max_lluvia, 0)
                    else:
                        ax2.set_ylim(0, rango_max_lluvia)
                    ticks = generar_ticks_precipitacion (rango_max_lluvia, intervalo_lluvia)
                    ax2.set_yticks(ticks)
                    ax2.axhline(y=0, color='cyan', linestyle='-', linewidth=2, alpha=0.5)
                    ax2.set_ylabel("Precipitación (mm)", fontsize=ejezise, rotation=270, labelpad=15)
        else:
            if pluviometro_data:
                idpluvio = str(pluviometro_data[0][0])
                estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idpluvio, 0)
                df_pluviometro = pd.DataFrame(pluviometro_data, columns=['Codigo', 'Fecha', 'Lectura'])
                df_pluviometro['Fecha'] = pd.to_datetime(df_pluviometro['Fecha'])
                ax2 = ax.twinx()
                ancho = calcular_ancho_barras(df_pluviometro['Fecha'])
                if estilo:
                    if posicionlluvia == 0:
                        ax2.set_ylim(int(estilo[3]), 0)
                    else:
                        ax2.set_ylim(0, int(estilo[3]))
                    barras_pluviometro = ax2.bar(df_pluviometro['Fecha'], df_pluviometro['Lectura'], color=estilo[5], width=ancho, label="Precipitación")
                    ticks = generar_ticks_precipitacion (int(estilo[3]), int(estilo[4]))
                    ax2.set_yticks(ticks)
                else:
                    if posicionlluvia == 0:
                        ax2.set_ylim(rango_max_lluvia, 0)
                    else:
                        ax2.set_ylim(0, rango_max_lluvia)
                    barras_pluviometro = ax2.bar(df_pluviometro['Fecha'], df_pluviometro['Lectura'], color='cyan', width=ancho, alpha=0.5, label="Precipitación")
                    ticks = generar_ticks_precipitacion (rango_max_lluvia, intervalo_lluvia)
                    ax2.set_yticks(ticks)
                ax2.set_ylabel("Precipitación (mm)", fontsize=ejezise, rotation=270, labelpad=15)

    etiquetas_lluvia = []
    if barras_pluviometro is not None and hasattr(barras_pluviometro, 'patches'):
        etiquetas_lluvia = configurar_lluvia_dinamica(
            ax, ax2, barras_pluviometro, fontsize=max(etiquesize - 1, 6), mostrar_valor=(config[24] == 0))

    col_voladuras = dibujar_voladuras(ax, voladura_data, tiempo, idproyecto,
                                  fecha_inicio=fecha_inicio, fecha_fin=fecha_fin)
    extras_leyenda = list(col_voladuras)

    # Graficar datos
    lineas = []
    lineas_principales = []
    lblecuacion_rcuadrado = ""
    if ax2 is not None:
        widget.mpl_ax2 = ax2
    if data:
        for idinstrumento, datos_equipo in df.groupby('Instrumento'):
            nombreequipo = str(datos_equipo['Equipo'].iloc[0])
            estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idinstrumento, 0)
            if estilo:
                if vertices == 1:
                    linea = plot_linea_suavizada(
                        ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                        marker='o', markersize=estilo[4] + 4,
                        linestyle=estilo[3], linewidth=estilo[4],
                        color=estilo[5], label=nombreequipo
                    )
                else:
                    linea = plot_linea_suavizada(
                        ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                        linestyle=estilo[3], linewidth=estilo[4],
                        color=estilo[5], label=nombreequipo
                    )
            else:
                if vertices == 1:
                    linea = plot_linea_suavizada(
                        ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                        marker='o', label=nombreequipo
                    )
                else:
                    linea = plot_linea_suavizada(
                        ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                        label=nombreequipo
                    )
            lineas.append(linea)
            lineas_principales.append(linea)

            # graficar cota piezometrica
            if tipo == "NF":
                for piezo, cotas in cotasmarcadas:
                    for cota in cotas:
                        if piezo[1] == str(idinstrumento):
                            if cota[0] != "":
                                if cota[0] == "Cota de Fundación":
                                    estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idinstrumento, 1)
                                    if estilo:
                                        linea, = ax.plot(datos_equipo['Fecha'], datos_equipo["Fundacion"], linestyle=estilo[3], linewidth=estilo[4], color=estilo[5], label=f"Fundación {nombreequipo}")
                                    else:
                                        linea, = ax.plot(datos_equipo['Fecha'], datos_equipo["Fundacion"], label=f"Fundación {nombreequipo}")
                                    if mostrarcota == 1:
                                        fechauno = datos_equipo['Fecha'].iloc[0]
                                        if fechauno > fecha_inicio:
                                            fechacota = fechauno
                                        else:
                                            fechacota = fecha_inicio
                                        resultado = df.loc[df['Fecha'] == fechacota, 'Fundacion']
                                        valor_fundacion = resultado.iloc[0] if not resultado.empty else datos_equipo["Fundacion"].iloc[0]
                                        ax.text(fechacota, valor_fundacion, f"  Fundación {valor_fundacion} msnm", horizontalalignment='left', verticalalignment='bottom', fontsize=cotasize)
                                else:
                                    estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idinstrumento, 2)
                                    if estilo:
                                        linea, = ax.plot(datos_equipo['Fecha'], datos_equipo["Superficie"], linestyle=estilo[3], linewidth=estilo[4], color=estilo[5], label=f"Superficie {nombreequipo}")
                                    else:
                                        linea, = ax.plot(datos_equipo['Fecha'], datos_equipo["Superficie"], label=f"Superficie {nombreequipo}")
                                    if mostrarcota == 1:
                                        fechauno = datos_equipo['Fecha'].iloc[0]
                                        if fechauno > fecha_inicio:
                                            fechacota = fechauno
                                        else:
                                            fechacota = fecha_inicio
                                        resultado = df.loc[df['Fecha'] == fechacota, 'Superficie']
                                        valor_superficie = resultado.iloc[0] if not resultado.empty else datos_equipo["Superficie"].iloc[0]
                                        ax.text(fechacota, valor_superficie, f"  Superficie {valor_superficie} msnm", horizontalalignment='left', verticalalignment='bottom', fontsize=cotasize)
                                lineas.append(linea)
            elif tipo == "AC":
                for piezo, cotas in cotasmarcadas:
                    for cota in cotas:
                        if piezo[1] == str(idinstrumento):
                            if cota[0] != "":
                                if cota[0] == "Cota de Fundación":
                                    estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idinstrumento, 1)
                                    if estilo:
                                        linea, = ax.plot(datos_equipo['Fecha'], datos_equipo["Fundacion"], linestyle=estilo[3], linewidth=estilo[4], color=estilo[5], label=f"Fundación {nombreequipo}")
                                    else:
                                        linea, = ax.plot(datos_equipo['Fecha'], datos_equipo["Fundacion"], label=f"Fundación {nombreequipo}")
                                    if mostrarcota == 1:
                                        fechauno = datos_equipo['Fecha'].iloc[0]
                                        if fechauno > fecha_inicio:
                                            fechacota = fechauno
                                        else:
                                            fechacota = fecha_inicio
                                        resultado = df.loc[df['Fecha'] == fechacota, 'Fundacion']
                                        valor_fundacion = resultado.iloc[0] if not resultado.empty else datos_equipo["Fundacion"].iloc[0]
                                        ax.text(fechacota, valor_fundacion, f"  Fundación {valor_fundacion} msnm", horizontalalignment='left', verticalalignment='bottom', fontsize=cotasize)
                                else:
                                    estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idinstrumento, 2)
                                    if estilo:
                                        linea, = ax.plot(datos_equipo['Fecha'], datos_equipo["Superficie"], linestyle=estilo[3], linewidth=estilo[4], color=estilo[5], label=f"Superficie {nombreequipo}")
                                    else:
                                        linea, = ax.plot(datos_equipo['Fecha'], datos_equipo["Superficie"], label=f"Superficie {nombreequipo}")
                                    if mostrarcota == 1:
                                        fechauno = datos_equipo['Fecha'].iloc[0]
                                        if fechauno > fecha_inicio:
                                            fechacota = fechauno
                                        else:
                                            fechacota = fecha_inicio
                                        resultado = df.loc[df['Fecha'] == fechacota, 'Superficie']
                                        valor_superficie = resultado.iloc[0] if not resultado.empty else datos_equipo["Superficie"].iloc[0]
                                        ax.text(fechacota, valor_superficie, f"  Superficie {valor_superficie} msnm", horizontalalignment='left', verticalalignment='bottom', fontsize=cotasize)
                                lineas.append(linea)

            # Graficar tendencias
            if equipostendencia:
                for instru, regresion, grado in equipostendencia:
                    if str(instru[0]) == str(idinstrumento):
                        if regresion == 'Lineal':
                            lineal = CalculosTendencias.dibujarTendenciaLineal(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, 1, nombreequipo, lineatenden, grosortenden, colortenden)
                            if tiempo != "FECHA":
                                ecualbl = CalculosTendencias.generarEcuacionTendencia(datos_equipo['Fecha'], datos_equipo[tipo], tiempo, 1)
                                lineal.set_label(f"{lineal.get_label()}:  {ecualbl}")
                            lineas.append(lineal)
                        elif regresion == 'Polinómica':
                            polino = CalculosTendencias.dibujarTendenciaLineal(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, grado, nombreequipo, lineatenden, grosortenden, colortenden)
                            if tiempo != "FECHA":
                                ecualbl = CalculosTendencias.generarEcuacionTendencia(datos_equipo['Fecha'], datos_equipo[tipo], tiempo, grado)
                                polino.set_label(f"{polino.get_label()}:  {ecualbl}")
                            lineas.append(polino)
                        elif regresion == 'Media Móvil':
                            media = CalculosTendencias.dibujarMediaMovil(datos_equipo['Fecha'], datos_equipo[tipo], ax, nombreequipo, grado, lineatenden, grosortenden, colortenden)
                            lineas.append(media)
                        elif regresion == 'Logarítmica':
                            logari, ecualbl = CalculosTendencias.dibujarTendenciaLogaritmica(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, nombreequipo, lineatenden, grosortenden, colortenden)
                            if tiempo != "FECHA":
                                logari.set_label(f"{logari.get_label()}:  {ecualbl}")
                            lineas.append(logari)
                        elif regresion == 'Exponencial':
                            exponen, ecualbl = CalculosTendencias.dibujarTendenciaExponencial(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, nombreequipo, lineatenden, grosortenden, colortenden)
                            if exponen:
                                if tiempo != "FECHA":
                                    exponen.set_label(f"{exponen.get_label()}:  {ecualbl}")
                                lineas.append(exponen)
                        elif regresion == 'Potencial':
                            potenci, ecualbl = CalculosTendencias.dibujarTendenciaPotencial(datos_equipo['Fecha'], datos_equipo[tipo], ax, tiempo, nombreequipo, lineatenden, grosortenden, colortenden)
                            if potenci:
                                if tiempo != "FECHA":
                                    potenci.set_label(f"{potenci.get_label()}:  {ecualbl}")
                                lineas.append(potenci)

            if labeltendencia:
                labeltendencia.setText("")

    if tipo == "NF":
        # graficar terrenos
        if dataterreno:
            df_terreno = pd.DataFrame(dataterreno, columns=['Codigo', 'Nombre', 'Fecha', 'Dias', 'Horas', 'Lectura'])
            if tiempo == "FECHA":
                df_terreno['Fecha'] = pd.to_datetime(df_terreno['Fecha'])
                tipoterre = "Fecha"
                if data is None:
                    df_terreno['Fecha'] = pd.to_datetime(df_terreno['Fecha'])
                    if fecha_inicio is None:
                        fecha_inicio = df_terreno['Fecha'].min()
                        fecha_fin = df_terreno['Fecha'].max()
                    fecha_inicio = pd.to_datetime(fecha_inicio)
                    fecha_fin = pd.to_datetime(fecha_fin)
            elif tiempo == "DIA":
                tipoterre = "Dias"
                if data is None:
                    if fecha_inicio is None:
                        fecha_inicio = df_terreno['Dias'].min()
                        fecha_fin = df_terreno['Dias'].max()
                    else:
                        val_min_tiempo = df_terreno['Dias'].min()
                        if isinstance(val_min_tiempo, str):
                            fechainiproyecto = datetime.strptime(val_min_tiempo, '%Y-%m-%d %H:%M:%S')
                        else:
                            fechainiproyecto = val_min_tiempo
                        unidtiempo = 1
                        difdiasini = fecha_inicio - fechainiproyecto
                        fecha_inicio = difdiasini.days * unidtiempo
                        difdiasfin = fecha_fin - fechainiproyecto
                        fecha_fin = difdiasfin.days * unidtiempo
            else:
                tipoterre = "Horas"
                if data is None:
                    if fecha_inicio is None:
                        fecha_inicio = df_terreno['Horas'].min()
                        fecha_fin = df_terreno['Horas'].max()
                    else:
                        val_min_tiempo = df_terreno['Horas'].min()
                        if isinstance(val_min_tiempo, str):
                            fechainiproyecto = datetime.strptime(val_min_tiempo, '%Y-%m-%d %H:%M:%S')
                        else:
                            fechainiproyecto = val_min_tiempo
                        unidtiempo = 24
                        difdiasini = fecha_inicio - fechainiproyecto
                        fecha_inicio = difdiasini.days * unidtiempo
                        difdiasfin = fecha_fin - fechainiproyecto
                        fecha_fin = difdiasfin.days * unidtiempo
            for idinstruterre, datos_terreno in df_terreno.groupby('Codigo'):
                nombreterre = str(datos_terreno['Nombre'].iloc[0])
                estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idinstruterre, 0)
                if estilo:
                    linea, = ax.plot(datos_terreno[tipoterre], datos_terreno['Lectura'], linestyle=estilo[3], linewidth=estilo[4], color=estilo[5], label=nombreterre)
                else:
                    linea, = ax.plot(datos_terreno[tipoterre], datos_terreno['Lectura'], label=nombreterre)
                lineas.append(linea)

    # Configuración de ejes y etiquetas
    ax.set_title(titulo, fontsize=titulozise)
    ax.set_xlabel(labelejex, fontsize=ejezise)
    ax.set_ylabel(labelejey, fontsize=ejezise)
    if tiempo == "FECHA":
        if config[21] == 1: # Si fechahora está activo
            formato = '%d %b %y\n%H:%M:%S' if config[22] == 1 else '%d/%m/%Y\n%H:%M:%S'
            ax.xaxis.set_major_formatter(mdates.DateFormatter(formato))
        else:
            ax.xaxis.set_major_formatter(DateFormatter('%d/%m/%Y'))
            
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda val, pos: '{:.{}f}'.format(val, decimales)))
    ax.grid(True, which='both', linestyle='--', linewidth=0.5)

    # Cálculo de etiquetas simétricas
    if tiempo == "FECHA":
        num_inicio = mdates.date2num(fecha_inicio)
        num_fin = mdates.date2num(fecha_fin)
        rango_total = num_fin - num_inicio
        intervalo_num = intervalo_dias 
    else:
        num_inicio = float(fecha_inicio)
        num_fin = float(fecha_fin)
        rango_total = num_fin - num_inicio
        intervalo_num = intervalo_dias

    if intervalo_num <= 0:
        num_etiquetas = 10
    else:
        num_etiquetas = int(rango_total / intervalo_num) + 1

    if num_etiquetas > 25: 
        avisolabels = True
        num_etiquetas = 15
    elif num_etiquetas < 2:
        num_etiquetas = 2

    etiquetas_numericas = np.linspace(num_inicio, num_fin, num_etiquetas)
    ax.set_xticks(etiquetas_numericas)
    ax.set_xlim([num_inicio, num_fin])
    
    plt.setp(ax.get_xticklabels(), rotation=90, ha="center", va="top", fontsize=etiquesize)
    plt.setp(ax.get_yticklabels(), fontsize=etiquesize)
    if mostrarlluvia == 0:
        if tiempo == "FECHA":
            if modulo == "PIEZOMETROS":
                plt.setp(ax2.get_yticklabels(), fontsize=etiquesize)
    else:
        if tiempo == "FECHA":
            if pluviometro_data:
                plt.setp(ax2.get_yticklabels(), fontsize=etiquesize)

    # CONFIGURAR EJE Y
    if ejeymin != 0 or ejeymax != 0:
        ax.set_ylim(ejeymin * medida, ejeymax * medida)
        maxejey = (ejeymax * medida) + 0.0001
        if ejeyprin > 0:
            tick_primarios = np.arange(ejeymin * medida, maxejey, ejeyprin * medida)
            if len(tick_primarios) > 1 and len(tick_primarios) < 100:
                ax.set_yticks(tick_primarios)
            else:
                avisolabels = True
        if ejeysecu > 0:
            tick_secundarios = np.arange(ejeymin * medida, maxejey, ejeysecu * medida)
            if len(tick_secundarios) > 1 and len(tick_secundarios) < 200:
                for tick in tick_secundarios:
                    ax.axhline(y=tick, color='gray', linestyle='--', linewidth=0.5)
            else:
                avisolabels = True
                
    # --- INICIALIZACIÓN HOVER ---
    annot = ax.annotate("", xy=(0,0), xytext=(15,15), textcoords="offset points",
                        bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#cccccc", lw=1, alpha=0.95),
                        arrowprops=dict(arrowstyle="-|>", connectionstyle="arc3,rad=0.2", color="#555555", lw=0.8))
    annot.set_visible(False)

    punto_resaltado, = ax.plot([], [], 'o', color='#dc3545', markersize=5, markeredgecolor='white', markeredgewidth=1, zorder=10)
    punto_resaltado.set_visible(False)
        # Marcador y etiqueta para modo evento
    marcador_evento, = ax.plot([], [], 'D', color='#ff4444', markersize=9,
                                markeredgecolor='white', markeredgewidth=1.5, zorder=11)
    marcador_evento.set_visible(False)

    label_evento = ax.annotate("", xy=(0, 0), xytext=(10, -20),
                                textcoords="offset points",
                                bbox=dict(boxstyle="round,pad=0.3", fc="#fff3cd",
                                          ec="#ffc107", lw=1, alpha=0.95),
                                fontsize=9, fontweight='bold', color='#856404',
                                annotation_clip=True)
    label_evento.set_visible(False)

    equipo_detectado = {'id': None, 'nombre': None}

    # =========================================================================
    # EVENTOS
    # =========================================================================
    linea_fantasma = ax.axvline(x=num_inicio, color='red', linestyle='--', linewidth=1.5, alpha=0.6)
    linea_fantasma.set_visible(False)

    instrumentos_dict = {}
    if data and not df.empty:
        for idinstrumento, datos_eq in df.groupby('Instrumento'):
            instrumentos_dict[str(idinstrumento)] = str(datos_eq['Equipo'].iloc[0])
    
    nombre_a_id = {v: k for k, v in instrumentos_dict.items()}

    ev_globales, ev_especificos = dibujar_eventos(ax, idproyecto, tipo_evento, instrumentos_dict, fecha_inicio, fecha_fin)
    objetos_eventos = ev_globales + ev_especificos
    objetos_eventos.extend(etiquetas_lluvia) 
    
    def toggle_ev_global(checked):
        for obj in ev_globales:
            try: obj.set_visible(checked)
            except: pass
        canvas.draw_idle()
    
    def toggle_ev_equipo(checked):
        for obj in ev_especificos:
            try: obj.set_visible(checked)
            except: pass
        canvas.draw_idle()
    
    def on_toggle_add_evento(checked):
        if not checked:
            marcador_evento.set_visible(False)
            label_evento.set_visible(False)
            linea_fantasma.set_visible(False)
            canvas.draw_idle()
    
    widget._handlers = {
        'toggle_ev_global': toggle_ev_global,
        'toggle_ev_equipo': toggle_ev_equipo,
        'on_toggle_add_evento': on_toggle_add_evento,
    }

    actualizar_estado_boton_evento(tiempo, btn_add_evento, check_ev_global, check_ev_equipo)

    # Los eventos nuevos deben respetar el estado actual de los checks
    for obj in ev_globales:
        obj.set_visible(check_ev_global.isChecked())
    for obj in ev_especificos:
        obj.set_visible(check_ev_equipo.isChecked())

    configurar_coordenadas_solo_primario(ax, ax2, tiempo, decimales)
    
    # =========================================================================
    def actualizar_leyenda():
        actualizar_leyenda_flujo(ax, canvas, figure, lineas, barras_pluviometro,
                                 fuente, leyendazise, extras=extras_leyenda)

    def on_resize(event):
        actualizar_leyenda()
        
    def procesar_datos_lectura_piezo_celda(id_proyecto, label, id_equipo, date, reading, tipo_piezo, modulo):
        date_obj = datetime.strptime(date, '%d/%m/%Y %H:%M:%S')
        formatted_date = date_obj.strftime('%Y-%m-%d %H:%M:%S')
        dialog = ModalDialog(widget, label, date, reading)
        if dialog.exec() != QDialog.Accepted:
            return

        if modulo == "PIEZOMETROS":
            respuesta = PiezometroController.ctrlOmitirLecturaPiezometro(id_proyecto, id_equipo, formatted_date, tipo_piezo)
        else:
            respuesta = CeldaController.ctrlOmitirLecturaCelda(id_proyecto, id_equipo, formatted_date)

        if respuesta:
            refrescar_tras_omitir(widget)
        else:
            mostrar_mensaje("Error", "No se pudo omitir la lectura.", "error")
                    
    def on_hover(event):
        axes_validos = [a for a in (ax, ax2) if a is not None]
        if event.inaxes not in axes_validos:
            if annot.get_visible(): annot.set_visible(False)
            if punto_resaltado.get_visible(): punto_resaltado.set_visible(False)
            if linea_fantasma.get_visible(): linea_fantasma.set_visible(False)
            if marcador_evento.get_visible(): marcador_evento.set_visible(False)
            if label_evento.get_visible(): label_evento.set_visible(False)
            canvas.draw_idle()
            return

        if btn_add_evento.isChecked():
            annot.set_visible(False)
            punto_resaltado.set_visible(False)
            linea_fantasma.set_xdata([event.xdata])
            linea_fantasma.set_visible(True)
            
            min_dist = 40
            cercano = None
            xlim, ylim = ax.get_xlim(), ax.get_ylim()
            
            for line in lineas:
                if not line.get_visible():
                    continue
                x_data, y_data = line.get_data()
                if tiempo == "FECHA":
                    try:
                        if hasattr(x_data, 'dtype') and (x_data.dtype == 'object' or np.issubdtype(x_data.dtype, np.datetime64)):
                            x_data = mdates.date2num(x_data)
                    except:
                        continue
                mask = ((x_data >= xlim[0]) & (x_data <= xlim[1]) &
                        (y_data >= ylim[0]) & (y_data <= ylim[1]))
                if not np.any(mask):
                    continue
                puntos_px = ax.transData.transform(np.column_stack([x_data[mask], y_data[mask]]))
                mouse = np.array([event.x, event.y])
                dists = np.sqrt(np.sum((puntos_px - mouse) ** 2, axis=1))
                if len(dists) > 0:
                    idx = np.argmin(dists)
                    if dists[idx] < min_dist:
                        min_dist = dists[idx]
                        cercano = (x_data[mask][idx], y_data[mask][idx], line.get_label())
            
            if cercano:
                fx, fy, nombre = cercano
                marcador_evento.set_data([fx], [fy])
                marcador_evento.set_visible(True)
                label_evento.xy = (fx, fy)
                label_evento.set_text(nombre)
                label_evento.set_visible(True)
                equipo_detectado['id'] = nombre_a_id.get(nombre)
                equipo_detectado['nombre'] = nombre
            else:
                marcador_evento.set_visible(False)
                label_evento.set_visible(False)
                equipo_detectado['id'] = None
                equipo_detectado['nombre'] = None
            
            canvas.draw_idle()
            return

        # MODO: INSPECTOR
        linea_fantasma.set_visible(False)
        marcador_evento.set_visible(False)
        label_evento.set_visible(False)
        if not check_inspector.isChecked(): return

        min_distancia = 30
        punto_encontrado = None
        xlim, ylim = ax.get_xlim(), ax.get_ylim()

        for line in lineas:
            if not line.get_visible(): continue
            x_data, y_data = line.get_data()
            if tiempo == "FECHA":
                try:
                    if hasattr(x_data, 'dtype') and (x_data.dtype == 'object' or np.issubdtype(x_data.dtype, np.datetime64)):
                         x_data = mdates.date2num(x_data)
                except Exception: continue 
            
            mask = (x_data >= xlim[0]) & (x_data <= xlim[1]) & (y_data >= ylim[0]) & (y_data <= ylim[1])
            if not np.any(mask): continue
            
            puntos_pixel = ax.transData.transform(np.column_stack([x_data[mask], y_data[mask]]))
            mouse_pos = np.array([event.x, event.y])
            distancias = np.sqrt(np.sum((puntos_pixel - mouse_pos)**2, axis=1))
            
            if len(distancias) > 0:
                idx_min = np.argmin(distancias)
                if distancias[idx_min] < min_distancia:
                    min_distancia = distancias[idx_min]
                    punto_encontrado = (x_data[mask][idx_min], y_data[mask][idx_min], line.get_label())

        if punto_encontrado:
            fecha_num, lectura_val, label_equipo = punto_encontrado
            punto_resaltado.set_data([fecha_num], [lectura_val])
            punto_resaltado.set_visible(True)
            
            punto_pixel = ax.transData.transform((fecha_num, lectura_val))
            x_rel, y_rel = ax.transAxes.inverted().transform(punto_pixel)
            
            offset_x, offset_y = 15, 15
            ha, va = 'left', 'bottom'
            if y_rel > 0.70: va, offset_y = 'top', -15
            if x_rel > 0.65: ha, offset_x = 'right', -15

            annot.xy = (fecha_num, lectura_val)
            annot.xytext = (offset_x, offset_y)
            annot.set_ha(ha)
            annot.set_va(va)
            
            str_x = formatear_x_inspector(fecha_num, tiempo)
            annot.set_text(f"{label_equipo}\n{etiqueta_tiempo(tiempo)}: {str_x}\nLectura: {lectura_val:.3f}")
            annot.set_fontsize(9)
            annot.set_color('#333333')
            annot.set_visible(True)
            annot.set_zorder(999)
            canvas.draw_idle()
        else:
            barra = None
            if tiempo == "FECHA" and ax2 is not None:
                barra = buscar_barra_lluvia(barras_pluviometro, event)
            if barra:
                mostrar_inspector_lluvia(ax, ax2, annot, punto_resaltado, barra, tiempo)
                canvas.draw_idle()
            elif annot.get_visible():
                annot.set_visible(False)
                punto_resaltado.set_visible(False)
                canvas.draw_idle()

    def on_click(event):
        if procesar_click_leyenda(ax, canvas, event):
            return

        def ocultar_etiquetas(eje):
            for text in eje.texts:
                if text not in objetos_eventos:
                    text.set_visible(False)

        # =====================================================================
        # CASO A: CREAR EVENTO (solo clic izquierdo)
        # =====================================================================
        if btn_add_evento.isChecked():
            if event.button != 1:
                return
            if event.inaxes == ax:
                fecha_clic = mdates.num2date(event.xdata).replace(tzinfo=None)

                eq_id = equipo_detectado.get('id')
                eq_nombre = equipo_detectado.get('nombre')

                dialog = EventosDialog(widget, fecha_clic, idproyecto, tipo_evento, eq_id, eq_nombre)
                if dialog.exec():
                    datos = dialog.obtener_datos()
                    exito = EventosController.ctrlCrearEvento(
                        idproyecto, datos['fecha'], datos['descripcion'], datos['color'],
                        datos['alcance'], tipo_evento, datos['id_instrumento']
                    )

                    if exito:
                        fecha_num_click = mdates.date2num(datos['fecha'])
                        nueva_linea = ax.axvline(x=datos['fecha'], color=datos['color'],
                                                 linestyle='--', linewidth=1.5, alpha=0.7)

                        desc_full = datos['descripcion']
                        texto_safe = (desc_full[:20] + '..') if len(desc_full) > 20 else desc_full

                        nuevo_texto = ax.annotate(
                            texto_safe,
                            xy=(fecha_num_click, 0.96),
                            xycoords=ax.get_xaxis_transform(),
                            xytext=(4, 0), textcoords='offset points',
                            rotation=90, va='top', ha='left',
                            color=datos['color'], fontsize=7, fontweight='bold',
                            annotation_clip=True, clip_on=True
                        )
                        nueva_linea._id_evento = exito
                        nueva_linea._texto = nuevo_texto
                        nuevo_texto._id_evento = exito
                        if datos['alcance'] == 'GLOBAL':
                            ev_globales.extend([nueva_linea, nuevo_texto])
                        else:
                            ev_especificos.extend([nueva_linea, nuevo_texto])
                        objetos_eventos.extend([nueva_linea, nuevo_texto])

                        canvas.draw()
                        btn_add_evento.setChecked(False)
                        mostrar_mensaje("Guardado", "Evento agregado.", "informacion")
                    else:
                        mostrar_mensaje("Error", "No se pudo guardar el evento.", "error")

                marcador_evento.set_visible(False)
                label_evento.set_visible(False)
                linea_fantasma.set_visible(False)
                canvas.draw_idle()
            return

        # =====================================================================
        # CASO B: igual que prismas (clic derecho = etiqueta, izquierdo = limpiar,
        #         Ctrl + izquierdo = omitir lectura)
        # =====================================================================
        if event.button not in (1, 3):
            return

        current_ax = ax2 if ax2 and ax2.in_axes(event) else ax

        if current_ax.in_axes(event) and event.xdata is not None and event.ydata is not None:
            for line in lineas:
                contains, _ = line.contains(event)
                if not contains:
                    continue

                label = line.get_label()
                line_data = df[df['Equipo'] == label].copy()
                if line_data.empty:
                    continue

                x = mdates.num2date(event.xdata).replace(tzinfo=None)
                if line_data['Fecha'].dt.tz is not None:
                    line_data['Fecha'] = line_data['Fecha'].dt.tz_localize(None)

                data_point = line_data.iloc[(line_data['Fecha'] - x).abs().argmin()]
                date = data_point['Fecha'].strftime('%d/%m/%Y %H:%M:%S')
                reading = round(data_point[tipo], 3)
                tipo_piezo = data_point['TipoPiezo']
                id_equipo = data_point['idEquipo']
                if modulo == "PIEZOMETROS" and str(tipo_piezo).upper() == 'PIEZOMETROCUERDA':
                    id_equipo = data_point['Instrumento']
                annotation_text = f"{label}\nFecha: {date}\nLectura: {reading}"

                # ---- Clic derecho: mostrar etiqueta amarilla ----
                if event.button == 3:
                    ocultar_etiquetas(current_ax)
                    fecha_num_data = mdates.date2num(data_point['Fecha'])
                    annotation = current_ax.annotate(
                        annotation_text, (fecha_num_data, data_point[tipo]),
                        textcoords="offset points", xytext=(10, 10),
                        ha='left', fontsize=etiquesize,
                        bbox=dict(facecolor='yellow', alpha=0.8, edgecolor='none'))
                    annotation.set_visible(True)
                    canvas.draw()
                    return

                # ---- Clic izquierdo ----
                if event.guiEvent.modifiers() & Qt.ControlModifier:
                    procesar_datos_lectura_piezo_celda(idproyecto, label, id_equipo, date, reading, tipo_piezo, modulo)
                else:
                    ocultar_etiquetas(current_ax)
                    canvas.draw()
                return

        # Clic izquierdo sobre zona vacía: limpiar etiquetas
        if event.button == 1 and not (event.guiEvent.modifiers() & Qt.ControlModifier):
            ocultar_etiquetas(current_ax)
            canvas.draw()

    canvas._h_resize = on_resize
    canvas._h_click = on_click
    canvas._h_hover = on_hover
    actualizar_leyenda()
    if avisolabels:
        mostrar_mensaje("Ejes", "No se aplicó la configuración de ejes.", "advertencia")

def procesar_grafica_analisis(widget, data, idx_nombre, idx_fecha, idx_lectura, labelejex, labelejey, titulo, tiempo, tipo, idproyecto, fecha_inicio=None, fecha_fin=None):
    avisolabels = False
    
    # --- CORRECCIÓN SQL SERVER: Validar tipo de dato antes de convertir ---
    if tiempo == "FECHA":
        if fecha_inicio:
            if isinstance(fecha_inicio, str):
                fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d %H:%M:%S')
        if fecha_fin:
            if isinstance(fecha_fin, str):
                fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d %H:%M:%S')
    # ----------------------------------------------------------------------
    
    # Convertir fechas a datetime y asignar valores por defecto
    df = pd.DataFrame(data, columns=['col_' + str(i) for i in range(len(data[0]))])
    df = df[[df.columns[0], df.columns[idx_nombre], df.columns[idx_fecha], df.columns[idx_lectura]]]
    df.columns = ['Instrumento', 'Nombre', 'Fecha', tipo]
    # validar formato filtrado
    if tiempo == "FECHA":
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        if fecha_inicio is None:
            fecha_inicio = df['Fecha'].min()
            fecha_fin = df['Fecha'].max()
        fecha_inicio = pd.to_datetime(fecha_inicio)
        fecha_fin = pd.to_datetime(fecha_fin)
    else:
        fecha_inicio = df['Fecha'].min()
        fecha_fin = df['Fecha'].max()
    # Ajustar limites de gráficas eje y
    ejeymin, ejeymax, ejeyprin, ejeysecu, intervalo_dias = 0, 0, 0, 0, 0
    dataeje = ConfiguracionController.ctrlObtenerConfiguracionEje(idproyecto, "ANALISIS", tipo)
    if dataeje:
        ejeymin, ejeymax, ejeyprin, ejeysecu = dataeje[4], dataeje[5], dataeje[6], dataeje[7]
        intervalo_dias = dataeje[8]
    # =========================================================
    # CORRECCIÓN: Validar fecha_inicio y fecha_fin antes de operar
    # =========================================================
    if fecha_inicio is None or fecha_fin is None:
        if tiempo == "FECHA":
            fecha_inicio = datetime.now()
            fecha_fin = datetime.now()
        else:
            fecha_inicio = 0.0
            fecha_fin = 0.0
    # =========================================================
    if tiempo == "FECHA":
        total_dias = (fecha_fin - fecha_inicio).days
    else:
        total_dias = (fecha_fin - fecha_inicio)
    if intervalo_dias == 0:
        intervalo_dias = total_dias / 10
    config = SoftwareConfiguracion.obtenerDataSoftware()
    SUAVIZADO_ESTADO = True if config[20] == 1 else False
    titulozise, ejezise, etiquesize, leyendazise = config[0], config[1], config[2], config[3]
    vertices, fuente, grosorlinea, grosorvertice, decimales = config[6], config[10], config[12], config[13], config[14]
    
    plt.rcParams['font.family'] = fuente
    figure, canvas, ax, tb = obtener_canvas_persistente(widget, "inspector")
    check_inspector = tb['check_inspector']

    # Graficar datos de desplazamiento
    lineas = []
    puntos_ini_reales, puntos_fin_reales = [], []
    if tiempo != "FECHA":
        punto_inicial = ax.scatter([], [], color='black', label='Punto Inicial', zorder=11, s=50, edgecolors='white', linewidths=0.6)
        punto_final = ax.scatter([], [], color='red', label='Punto Final', zorder=11, s=50, edgecolors='white', linewidths=0.6)
        lineas.append(punto_inicial)
        lineas.append(punto_final)
    for idinstrumento, datos_equipo in df.groupby('Instrumento'):
        nombreequipo = str(datos_equipo['Nombre'].iloc[0])
        # Graficar todos los puntos intermedios en azul
        estilo = ConfiguracionController.ctrlTraerEstiloEquipoGrafica(idproyecto, idinstrumento, 0)
        if estilo:
            if vertices == 1:
                linea = plot_linea_suavizada(
                    ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                    marker='o', markersize=estilo[4] + 4,
                    linestyle=estilo[3], linewidth=estilo[4],
                    color=estilo[5], label=nombreequipo
                )
            else:
                linea = plot_linea_suavizada(
                    ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                    linestyle=estilo[3], linewidth=estilo[4],
                    color=estilo[5], label=nombreequipo
                )
        else:
            if vertices == 1:
                linea = plot_linea_suavizada(
                    ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                    marker='o', markersize=grosorvertice,
                    linewidth=grosorlinea, linestyle='-',
                    label=nombreequipo
                )
            else:
                linea = plot_linea_suavizada(
                    ax, datos_equipo['Fecha'], datos_equipo[tipo], tiempo, activo=SUAVIZADO_ESTADO,
                    linewidth=grosorlinea, linestyle='-',
                    label=nombreequipo
                )
        lineas.append(linea)
        # Resaltar el primer y Punto Final
        if tiempo != "FECHA":
            puntos_ini_reales.append(ax.scatter([datos_equipo['Fecha'].iloc[0]], [datos_equipo[tipo].iloc[0]],
                                                color='black', label='_nolegend_', zorder=11, s=50, edgecolors='white', linewidths=0.6))
            puntos_fin_reales.append(ax.scatter([datos_equipo['Fecha'].iloc[-1]], [datos_equipo[tipo].iloc[-1]],
                                                color='red', label='_nolegend_', zorder=11, s=50, edgecolors='white', linewidths=0.6))
    # Validar
    if tiempo != "FECHA":
        punto_inicial._asociados = puntos_ini_reales
        punto_final._asociados = puntos_fin_reales
    # Configuración de ejes y etiquetas
    ax.set_title(titulo, fontsize=titulozise)
    ax.set_xlabel(labelejex, fontsize=ejezise)
    ax.set_ylabel(labelejey, fontsize=ejezise)
    if tiempo == "FECHA":
        if config[21] == 1: # Si fechahora está activo
            formato = '%d %b %y\n%H:%M:%S' if config[22] == 1 else '%d/%m/%Y\n%H:%M:%S'
            ax.xaxis.set_major_formatter(mdates.DateFormatter(formato))
        else:
            ax.xaxis.set_major_formatter(DateFormatter('%d/%m/%Y'))
    if tipo == "VEN":
        ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda val, pos: '{:.{}f}'.format(val, decimales)))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda val, pos: '{:.{}f}'.format(val, decimales)))
    ax.grid(True, which='both', linestyle='--', linewidth=0.5)

    # -----------------------------------------------------------------------------
    # MEJORA VISUAL: CÁLCULO DE ETIQUETAS SIMÉTRICAS (ANÁLISIS)
    # -----------------------------------------------------------------------------
    if tiempo == "FECHA":
        num_inicio = mdates.date2num(fecha_inicio)
        num_fin = mdates.date2num(fecha_fin)
        rango_total = num_fin - num_inicio
        intervalo_num = intervalo_dias
    else:
        num_inicio = float(fecha_inicio)
        num_fin = float(fecha_fin)
        rango_total = num_fin - num_inicio
        intervalo_num = intervalo_dias

    if intervalo_num <= 0:
        num_etiquetas = 10
    else:
        num_etiquetas = int(rango_total / intervalo_num) + 1

    if num_etiquetas > 25:
        avisolabels = True
        num_etiquetas = 15
    elif num_etiquetas < 2:
        num_etiquetas = 2

    etiquetas_numericas = np.linspace(num_inicio, num_fin, num_etiquetas)
    ax.set_xticks(etiquetas_numericas)
    ax.set_xlim([num_inicio, num_fin])
    # -----------------------------------------------------------------------------

    # ajustar las etiquetas
    plt.setp(ax.get_xticklabels(), rotation=90, ha="center", va="top", fontsize=etiquesize)
    plt.setp(ax.get_yticklabels(), fontsize=etiquesize)
    # CONFIGURAR EJE Y
    if ejeymin != 0 or ejeymax != 0:
        ax.set_ylim(ejeymin, ejeymax)
        # Calcula los intervalos primarios
        maxejey = ejeymax + 0.0001
        if ejeyprin > 0:
            tick_primarios = np.arange(ejeymin, maxejey, ejeyprin)
            if len(tick_primarios) > 1 and len(tick_primarios) < 100:
                ax.set_yticks(tick_primarios)
            else:
                avisolabels = True
        # Calcula los intervalos secundarios
        if ejeysecu > 0:
            tick_secundarios = np.arange(ejeymin, maxejey, ejeysecu)
            if len(tick_secundarios) > 1 and len(tick_secundarios) < 200:
                for tick in tick_secundarios:
                    ax.axhline(y=tick, color='gray', linestyle='--', linewidth=0.5)
            else:
                avisolabels = True
    # --- INICIALIZACIÓN HOVER ANALISIS ---
    annot = ax.annotate("", xy=(0,0), xytext=(15,15), textcoords="offset points",
                        bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#cccccc", lw=1, alpha=0.95),
                        arrowprops=dict(arrowstyle="-|>", connectionstyle="arc3,rad=0.2", color="#555555", lw=0.8))
    annot.set_visible(False)
    # Nota: En análisis a veces usas scatter, pero un plot vacío funciona para el punto resaltado
    punto_resaltado, = ax.plot([], [], 'o', color='#dc3545', markersize=5, markeredgecolor='white', markeredgewidth=1, zorder=10)
    punto_resaltado.set_visible(False)
    # -------------------------------------
    def actualizar_leyenda():
        actualizar_leyenda_flujo(ax, canvas, figure, lineas, None, fuente, leyendazise, left=0.15, right=0.90)

    def on_resize(event):
        actualizar_leyenda()
    
    def on_hover(event):
        # 1. Validaciones
        if not check_inspector.isChecked() or event.inaxes != ax:
            if annot.get_visible():
                annot.set_visible(False)
                punto_resaltado.set_visible(False)
                canvas.draw_idle()
            return

        # 2. Configuración de búsqueda
        min_distancia = 30 # Radio de captura (píxeles) más preciso
        punto_encontrado = None
        xlim = ax.get_xlim()
        ylim = ax.get_ylim()

        # 3. Búsqueda del punto más cercano
        for line in lineas:
            # Ignorar líneas que no son datos (como líneas de tendencia si no se desean, o bordes)
            if not line.get_visible(): continue
            if not hasattr(line, 'get_data'): continue
            x_data, y_data = line.get_data()
            
            # Conversión segura de fechas
            if tiempo == "FECHA":
                try:
                    if hasattr(x_data, 'dtype') and (x_data.dtype == 'object' or np.issubdtype(x_data.dtype, np.datetime64)):
                         x_data = mdates.date2num(x_data)
                except Exception:
                    continue 

            # Filtrar solo puntos visibles en el zoom actual (Optimización)
            mask = (x_data >= xlim[0]) & (x_data <= xlim[1]) & (y_data >= ylim[0]) & (y_data <= ylim[1])
            if not np.any(mask): continue
            
            x_visibles = x_data[mask]
            y_visibles = y_data[mask]
            
            # Transformar a píxeles
            puntos_pixel = ax.transData.transform(np.column_stack([x_visibles, y_visibles]))
            mouse_pos = np.array([event.x, event.y])
            
            distancias = np.sqrt(np.sum((puntos_pixel - mouse_pos)**2, axis=1))
            if len(distancias) == 0: continue

            idx_min = np.argmin(distancias)
            dist_actual = distancias[idx_min]
            
            if dist_actual < min_distancia:
                min_distancia = dist_actual
                punto_encontrado = (x_visibles[idx_min], y_visibles[idx_min], line.get_label())

        # 4. Mostrar anotación si se encontró punto
        if punto_encontrado:
            fecha_num, lectura_val, label_equipo = punto_encontrado
            
            # Posicionar punto resaltado
            punto_resaltado.set_data([fecha_num], [lectura_val])
            punto_resaltado.set_visible(True)
            
            # Posicionamiento inteligente del cuadro
            punto_pixel = ax.transData.transform((fecha_num, lectura_val))
            punto_relativo = ax.transAxes.inverted().transform(punto_pixel)
            x_rel, y_rel = punto_relativo

            offset_x = 15
            offset_y = 15
            ha = 'left'
            va = 'bottom'

            if y_rel > 0.70:
                va = 'top'
                offset_y = -15
            if x_rel > 0.65:
                ha = 'right'
                offset_x = -15

            annot.xy = (fecha_num, lectura_val)
            annot.xytext = (offset_x, offset_y) 
            annot.set_ha(ha)
            annot.set_va(va)
            
            # Formato de Texto Profesional
            str_x = formatear_x_inspector(fecha_num, tiempo)
            text = f"{label_equipo}\n{etiqueta_tiempo(tiempo)}: {str_x}\nLectura: {lectura_val:.3f}"
            annot.set_text(text)
            
            # Estilo de fuente
            annot.set_fontsize(9)
            annot.set_color('#333333')
            
            annot.set_visible(True)
            annot.set_zorder(999)
            canvas.draw_idle()
        
        else:
            if annot.get_visible():
                annot.set_visible(False)
                punto_resaltado.set_visible(False)
                canvas.draw_idle()
                    
    canvas._h_resize = on_resize
    canvas._h_hover = on_hover
    canvas._h_click = lambda event: procesar_click_leyenda(ax, canvas, event)
    actualizar_leyenda()
    if avisolabels:
        mostrar_mensaje("Ejes", "No se aplicó la configuración de ejes.", "advertencia")

def procesar_grafica_histograma(widget, data, intervalos, nombreequipo, idx_lectura, labelejex, labelejey, titulo):
    # Convertir fechas a datetime y asignar valores por defecto
    df = pd.DataFrame(data, columns=['col_' + str(i) for i in range(len(data[0]))])
    df = df[[df.columns[idx_lectura]]]
    df.columns = ['Lectura']
    config = SoftwareConfiguracion.obtenerDataSoftware()
    titulozise, ejezise, etiquesize, leyendazise, fuente = config[0], config[1], config[2], config[3], config[10]
    plt.rcParams['font.family'] = fuente
    figure, canvas, ax, tb = obtener_canvas_persistente(widget, "simple")
    # Graficar datos de desplazamiento
    ax.hist(df['Lectura'], bins=intervalos, edgecolor='black', alpha=0.5, label=nombreequipo)
    # Configuración de ejes y etiquetas
    ax.set_title(titulo, fontsize=titulozise)
    ax.set_xlabel(labelejex, fontsize=ejezise)
    ax.set_ylabel(labelejey, fontsize=ejezise)
    ax.grid(False)
    # validar las etiquetas
    plt.setp(ax.get_xticklabels(), fontsize=etiquesize)
    plt.setp(ax.get_yticklabels(), fontsize=etiquesize)
    # Configuración de leyenda
    ax.legend(fontsize=leyendazise)
    #ax.legend(loc='upper center', bbox_to_anchor=(1, 0.5), prop={'size': leyendazise})
    figure.subplots_adjust(left=0.08, right=0.95, top=0.95, bottom=0.25)
    canvas.draw_idle()