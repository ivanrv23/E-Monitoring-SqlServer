import threading
import numpy as np
import matplotlib.dates as mdates
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.ticker import FormatStrFormatter, MultipleLocator
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QLabel,  QHBoxLayout, QCheckBox,
                               QDoubleSpinBox, QSpinBox, QDialogButtonBox, QWidget, QComboBox, QTreeWidget, QPushButton, QLineEdit)
from utils.shared.asistentedevoz import AsistenteVoz
from PySide6.QtCore import Qt, QTimer
from controllers.TiltmeterController import TiltmeterController
from modules.datos.equipostiltmeter import EquiposTiltmeter
from modules.tiltmeter.graficarTiltmeter import GraficarTiltmeter
from utils.shared.guardarImagenReporte import ReporteImage
from utils.shared.graficareporte import GraficaReporte
from utils.common.alertas import mostrar_mensaje
from utils.shared.personalizacion import Personalizacion
from controllers.UmbralController import UmbralController
from utils.shared.graficarUmbrales import GraficarUmbrales
from controllers.InstrumentacionController import InstrumentacionController
from utils.generic.graficarumbralespersonalizados import graficarUmbralesPersonalizado

DECIMALES = {"angular": 5, "temperatura": 2, "versus": 5}


def dialogo_ejes_fecha(actual):
    dialogo = QDialog()
    dialogo.setWindowTitle("Configuración de Ejes")
    layout = QVBoxLayout(dialogo)
    titulo = QLabel("Configurar Ejes de la Gráfica")
    titulo.setAlignment(Qt.AlignCenter)
    titulo.setStyleSheet("font-size: 14pt;")
    layout.addWidget(titulo)

    formulario = QFormLayout()
    layout.addLayout(formulario)
    casillas = []
    for i, texto in enumerate(["Límite inferior (eje Y):", "Límite superior (eje Y):",
                               "Intervalo principal (eje Y):", "Intervalo secundario (eje Y):"]):
        casilla = QDoubleSpinBox()
        casilla.setDecimals(5)
        casilla.setRange(-1e9 if i < 2 else 0, 1e9)
        casilla.setValue(actual[i])
        formulario.addRow(texto, casilla)
        casillas.append(casilla)
    dias = QSpinBox()
    dias.setRange(0, 3650)
    dias.setValue(int(actual[4]))
    formulario.addRow("Intervalo días (eje X):", dias)
    casillas.append(dias)

    restablecer = QPushButton("Restablecer Valores")
    restablecer.clicked.connect(lambda: [c.setValue(0) for c in casillas])
    layout.addWidget(restablecer)
    botones = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    botones.button(QDialogButtonBox.Save).setText("Guardar")
    botones.button(QDialogButtonBox.Cancel).setText("Cancelar")
    botones.accepted.connect(dialogo.accept)
    botones.rejected.connect(dialogo.reject)
    layout.addWidget(botones)

    estado = dialogo.exec() == QDialog.Accepted
    return estado, tuple(c.value() for c in casillas)


def aplicar_formato(widget, tipo, ejes=None):
    lienzos = [w for w in widget.findChildren(QWidget) if isinstance(w, FigureCanvasQTAgg)]
    if not lienzos:
        return
    figura = lienzos[-1].figure
    for ax in figura.axes:
        _formatear_eje(ax, tipo, ejes)
    if not figura.legends:
        figura.tight_layout()
    else:
        figura.subplots_adjust(bottom=0.22)
    lienzos[-1].draw_idle()


def _formatear_eje(ax, tipo, ejes):
    ax.title.set_fontsize(10)
    ax.xaxis.label.set_fontsize(10)
    ax.yaxis.label.set_fontsize(10)
    ax.tick_params(axis="both", which="major", labelsize=8)
    numero = f"%.{DECIMALES.get(tipo, 5)}f"
    ax.yaxis.set_major_formatter(FormatStrFormatter(numero))
    leyenda = ax.get_legend()
    if leyenda:
        for texto in leyenda.get_texts():
            texto.set_fontsize(8)

    if tipo == "versus":
        ax.xaxis.set_major_formatter(FormatStrFormatter(numero))
        ax.tick_params(axis="x", labelrotation=90)
        return

    y_min, y_max, principal, secundario, dias = ejes or (0, 0, 0, 0, 0)
    if y_max > y_min:
        ax.set_ylim(y_min, y_max)
    rango = abs(np.diff(ax.get_ylim())[0])
    if principal > 0 and rango / principal <= 200:
        ax.yaxis.set_major_locator(MultipleLocator(principal))
    if secundario > 0 and rango / secundario <= 1000:
        ax.yaxis.set_minor_locator(MultipleLocator(secundario))

    # Solo series de datos, sin líneas de umbral ni de eventos
    fechas = [np.asarray(l.get_xdata(orig=False), dtype=float) for l in ax.lines
              if all(l.get_transform().contains_branch_seperately(ax.transData))]
    fechas = [f for f in fechas if f.size]
    if not fechas:
        return
    fechas = np.concatenate(fechas)
    inicio, fin = np.nanmin(fechas), np.nanmax(fechas)
    if inicio == fin:
        inicio, fin = inicio - 1, fin + 1

    if dias > 0:
        marcas = np.arange(inicio, fin + 1e-6, dias)
    else:
        marcas = np.linspace(inicio, fin, int(min(10, max(1, np.ceil(fin - inicio)))) + 1)
    ax.set_xlim(inicio, fin)
    ax.set_xticks(marcas)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m/%Y"))
    ax.tick_params(axis="x", labelrotation=90)
    ax.set_xlabel("Fechas", fontsize=10)

def quitar_inspector(widget):
    for barra in widget.findChildren(QWidget, "barra_inspector"):
        barra.setObjectName("")
        barra.hide()
        barra.toolbar.removeAction(barra.accion)
        barra.accion.deleteLater()


def agregar_inspector(widget, tipo, total):
    quitar_inspector(widget)
    hijos = widget.findChildren(QWidget)
    lienzos = [w for w in hijos if isinstance(w, FigureCanvasQTAgg)]
    barras = [w for w in hijos if isinstance(w, NavigationToolbar2QT)]
    if not lienzos or not barras:
        print("Inspector: no se encontró la gráfica o su barra de herramientas")
        return
    lienzo, toolbar = lienzos[-1], barras[-1]

    barra = QWidget()
    barra.setObjectName("barra_inspector")
    fila = QHBoxLayout(barra)
    fila.setContentsMargins(0, 0, 8, 0)
    fila.addStretch()
    etiqueta = QLabel(f"Total: {total}")
    etiqueta.setStyleSheet("font-weight: bold;")
    fila.addWidget(etiqueta)
    casilla = QCheckBox("Inspector de Datos")
    casilla.setStyleSheet("font-weight: bold;")
    casilla.setChecked(TiltmeterView.inspector_activo)
    fila.addWidget(casilla)
    barra.toolbar = toolbar
    barra.accion = toolbar.addWidget(barra)

    notas = {}

    def ocultar():
        visibles = [n for n in notas.values() if n.get_visible()]
        for nota in visibles:
            nota.set_visible(False)
        if visibles:
            lienzo.draw_idle()

    def mover(evento):
        if not casilla.isChecked() or evento.inaxes is None:
            ocultar()
            return
        cercano = None
        for ax in lienzo.figure.axes:
            for linea in ax.lines:
                if not all(linea.get_transform().contains_branch_seperately(ax.transData)):
                    continue
                datos = np.asarray(linea.get_xydata(), dtype=float)
                if not datos.size:
                    continue
                pixeles = ax.transData.transform(datos)
                distancias = np.hypot(pixeles[:, 0] - evento.x, pixeles[:, 1] - evento.y)
                if np.isnan(distancias).all():
                    continue
                i = np.nanargmin(distancias)
                if distancias[i] <= 15 and (cercano is None or distancias[i] < cercano[0]):
                    cercano = (distancias[i], ax, linea, datos[i], pixeles[i])
        if cercano is None:
            ocultar()
            return

        _, ax, linea, (x, y), (px, py) = cercano
        decimales = DECIMALES.get(tipo, 5)
        if tipo == "versus":
            texto_x = f"X: {x:.{decimales}f}"
        else:
            texto_x = f"Fecha: {mdates.num2date(x):%d/%m/%Y %H:%M}"
        nombre = linea.get_label()
        if nombre.startswith("_"):
            nombre = "Dato"

        if ax not in notas:
            notas[ax] = ax.annotate(
                "", xy=(0, 0), xytext=(0, 0), textcoords="offset points",
                fontsize=8, zorder=20, annotation_clip=False,
                bbox=dict(boxstyle="round", fc="white", ec="gray"))
            notas[ax].set_in_layout(False)
        for otra in notas.values():
            otra.set_visible(False)
        nota = notas[ax]
        derecha = px > ax.bbox.x0 + ax.bbox.width / 2
        arriba = py > ax.bbox.y0 + ax.bbox.height / 2
        nota.xy = (x, y)
        nota.set_position((-10 if derecha else 10, -10 if arriba else 10))
        nota.set_horizontalalignment("right" if derecha else "left")
        nota.set_verticalalignment("top" if arriba else "bottom")
        nota.set_text(f"{nombre}\n{texto_x}\nY: {y:.{decimales}f}")
        nota.set_visible(True)
        lienzo.draw_idle()

    anterior = getattr(lienzo, "cid_inspector", None)
    if anterior is not None:
        lienzo.mpl_disconnect(anterior)
    lienzo.cid_inspector = lienzo.mpl_connect("motion_notify_event", mover)

    def cambiar(activo):
        TiltmeterView.inspector_activo = activo
        if not activo:
            ocultar()

    casilla.toggled.connect(cambiar)

class TiltmeterView:
    # Debe coincidir con el tipo_equipo que guardas en la tabla instrumentacion
    TIPO = "TILTMETER"

    main = None
    idproyecto = None
    nameproyecto = "SIN PROYECTO"
    estadochecklist = True
    estadoPagina = True
    timer_busqueda = None
    ejes = {}
    umbral_componente = None
    inspector_activo = False

    @staticmethod
    def inicializarVistaTiltmeter(main, proyectoid, proyectoname):
        TiltmeterView.main = main
        TiltmeterView.idproyecto = proyectoid
        TiltmeterView.nameproyecto = proyectoname
        tree = main.findChild(QTreeWidget, "tree_actual_tiltmeters")

        if TiltmeterView.estadochecklist:
            tree.setHeaderLabels([proyectoname.upper()])
            EquiposTiltmeter.inicializar_lista_equipos(tree, proyectoid, proyectoname)
            TiltmeterView.estadochecklist = False

        if not TiltmeterView.estadoPagina:
            return

        # Árbol
        tree.itemClicked.connect(TiltmeterView.checkProyectoActual)
        tree.setContextMenuPolicy(Qt.CustomContextMenu)
        tree.customContextMenuRequested.connect(TiltmeterView.clicDerechoProyectoActual)
        TiltmeterView._crearBuscador(tree)

        # Combos
        combo_tipo = main.findChild(QComboBox, "cb_tipo_graficas_tiltmeter")
        combo_tipo.clear()
        for texto, clave in [("Variación Angular", "angular"),
                             ("Temperatura", "temperatura"),
                             ("X vs Y", "versus")]:
            combo_tipo.addItem(texto, clave)

        combo_medida = main.findChild(QComboBox, "combo_medida_tiltmeter")
        combo_medida.clear()
        for texto, clave in [("Grados (°)", "grados")]:
            combo_medida.addItem(texto, clave)

        # Redibujar al cambiar de gráfica o de unidad
        for combo in (combo_tipo, combo_medida):
            combo.currentIndexChanged.connect(
                lambda _: TiltmeterView.obtenerMostrarMarcados(tree))

        # Botones
        def boton(nombre, funcion):
            btn = main.findChild(QPushButton, nombre)
            if btn:
                btn.clicked.connect(lambda: funcion())
            else:
                print("No se encontró el botón:", nombre)

        boton("btn_refrescar_vista_tiltmeter",
              lambda: TiltmeterView.obtenerMostrarMarcados(tree))
        boton("btn_imagen_tiltmeter",
              lambda: TiltmeterView.mostrarDialogoReporte(tree, "General"))
        boton("btn_reporte_grafica_tiltmeter",
              lambda: TiltmeterView.mostrarDialogoReporte(tree, "Anexos"))
        boton("btn_ejes_tiltmeter", lambda: TiltmeterView.configurarEjes(tree))
        boton("btn_umbral_tiltmeter", lambda: TiltmeterView.alternarUmbrales(tree))
        boton("btn_voz_tiltmeter", lambda: TiltmeterView.iniciarAsistenteVoz(tree))

        TiltmeterView.estadoPagina = False

    @staticmethod
    def configurarEjes(tree):
        tipo = TiltmeterView.main.findChild(
            QComboBox, "cb_tipo_graficas_tiltmeter").currentData()
        if tipo == "versus":
            actual = TiltmeterView.ejes.get(tipo, (0,) * 8)
            estado, *valores = Personalizacion.dialogoConfiguracionEjesTDR("IP", *actual, 1)
        else:
            estado, valores = dialogo_ejes_fecha(TiltmeterView.ejes.get(tipo, (0,) * 5))
        if estado:
            TiltmeterView.ejes[tipo] = tuple(valores)
            TiltmeterView.obtenerMostrarMarcados(tree)

    @staticmethod
    def _crearBuscador(tree):
        buscador = TiltmeterView.main.findChild(QLineEdit, "input_buscar_tiltmeter")
        if buscador is None:
            buscador = QLineEdit()
            buscador.setObjectName("input_buscar_tiltmeter")
            buscador.setPlaceholderText("Buscar equipo...")
            layout = tree.parentWidget().layout()
            if layout is not None:
                layout.insertWidget(layout.indexOf(tree), buscador)

        TiltmeterView.timer_busqueda = QTimer()
        TiltmeterView.timer_busqueda.setSingleShot(True)
        TiltmeterView.timer_busqueda.timeout.connect(
            lambda: EquiposTiltmeter.filtrarArbolPorTexto(tree, buscador.text()))
        buscador.textChanged.connect(
            lambda: TiltmeterView.timer_busqueda.start(250))

    @staticmethod
    def _tree():
        return TiltmeterView.main.findChild(QTreeWidget, "tree_actual_tiltmeters")

    @staticmethod
    def _widget():
        return TiltmeterView.main.findChild(QWidget, "widget_tiltmeter")

    @staticmethod
    def checkProyectoActual(item, column):
        tree = TiltmeterView._tree()
        EquiposTiltmeter.validarMarcadoCheckbox(
            item, column, tree, lambda: TiltmeterView.obtenerMostrarMarcados(tree))

    @staticmethod
    def clicDerechoProyectoActual(point):
        tree = TiltmeterView._tree()
        EquiposTiltmeter.validarOpcionesMenuCheckbox(
            point, tree, lambda: TiltmeterView.obtenerMostrarMarcados(tree),
            TiltmeterView.reiniciarVistasAfectadas)

    @staticmethod
    def reiniciarVistasAfectadas(tipoequipo="Todos"):
        from views.datos_view import DatosView
        from views.visor_view import VisorView
        for vista, funcion in ((DatosView, "reiniciarVistaDatos"),
                               (VisorView, "reiniciarVistaVisor")):
            getattr(vista, funcion)(TiltmeterView.main, TiltmeterView.idproyecto,
                                    TiltmeterView.nameproyecto)

    @staticmethod
    def obtenerListaEquiposMarcados(lista):
        return [(region, equipos)
                for region, instrumentos in lista.items()
                for tipo, equipos in instrumentos.items()
                if tipo[0] == TiltmeterView.TIPO]

    @staticmethod
    def obtenerMostrarMarcados(tree):
        lista = EquiposTiltmeter.obtener_todos_elementos_marcados(tree)
        marcados = TiltmeterView.obtenerListaEquiposMarcados(lista) if lista else []
        if marcados:
            TiltmeterView.graficarMarcados(marcados)
        else:
            TiltmeterView.limpiarGrafica()

    @staticmethod
    def graficarMarcados(marcados):
        widget = TiltmeterView._widget()
        if widget is None:
            print("No se encontró el widget: widget_tiltmeter")
            return
        tipo = TiltmeterView.main.findChild(QComboBox, "cb_tipo_graficas_tiltmeter").currentData()
        combo_medida = TiltmeterView.main.findChild(QComboBox, "combo_medida_tiltmeter")

        series = TiltmeterController.ctrlObtenerSeries(
            TiltmeterView.idproyecto, marcados, combo_medida.currentData())
        if not series:
            quitar_inspector(widget)
            GraficarTiltmeter.mensaje(widget, "Los equipos marcados no tienen lecturas activas.")
            return

        unidad = combo_medida.currentText()
        ejes = TiltmeterView.ejes.get(tipo)
        GraficarTiltmeter.ejes = ejes if tipo == "versus" else None
        GraficarTiltmeter.ejes_x = tipo == "versus"
        if tipo == "temperatura":
            GraficarTiltmeter.graficar_temperatura(widget, series)
        elif tipo == "angular":
            GraficarTiltmeter.graficar_variacion(widget, series, unidad)
        else:
            GraficarTiltmeter.graficar_xy(widget, series, unidad)
        TiltmeterView.dibujarUmbrales(tipo, marcados)
        aplicar_formato(widget, tipo, ejes)
        total = sum(len(equipos) for _, equipos in marcados)
        agregar_inspector(widget, tipo, total)

    @staticmethod
    def limpiarGrafica():
        widget = TiltmeterView._widget()
        if widget is not None:
            GraficarTiltmeter.limpiar(widget)

    @staticmethod
    def mostrarDialogoReporte(tree, tiporeporte):
        if not TiltmeterView.idproyecto:
            return
        if not EquiposTiltmeter.obtener_todos_elementos_marcados(tree):
            return
        widget = TiltmeterView._widget()
        combo = TiltmeterView.main.findChild(QComboBox, "cb_tipo_graficas_tiltmeter")
        dialogo = (GraficaReporte.mostrarDialogoImagenVisor if tiporeporte == "General"
                   else ReporteImage.modalImagenReporte)
        dialogo(widget, "Tiltmeter", combo.currentData(), combo.currentText(),
                TiltmeterView.idproyecto, "Tiltmeter")

    @staticmethod
    def reiniciarVistaTiltmeter(main, proyectoid, proyectoname):
        TiltmeterView.main = main
        TiltmeterView.idproyecto = proyectoid
        TiltmeterView.nameproyecto = proyectoname
        TiltmeterView.estadochecklist = True
        TiltmeterView.limpiarGrafica()
        TiltmeterView.ejes = {}
        buscador = main.findChild(QLineEdit, "input_buscar_tiltmeter")
        if buscador is not None:
            buscador.blockSignals(True)
            buscador.clear()
            buscador.blockSignals(False)
        TiltmeterView.umbral_componente = None

    @staticmethod
    def alternarUmbrales(tree):
        widget = TiltmeterView._widget()

        # Si ya hay umbrales dibujados, se quitan
        if GraficarUmbrales.clean_on_widget(widget, 'linea'):
            TiltmeterView.umbral_componente = None
            return

        tipo = TiltmeterView.main.findChild(
            QComboBox, "cb_tipo_graficas_tiltmeter").currentData()
        if tipo == "versus":
            mostrar_mensaje("Umbrales", "Disponible en Variación Angular y Temperatura.",
                            "informacion")
            return

        lista = EquiposTiltmeter.obtener_todos_elementos_marcados(tree)
        marcados = TiltmeterView.obtenerListaEquiposMarcados(lista) if lista else []
        if not marcados:
            return

        opciones = UmbralController.ctrlListarUmbralesGeneralesDisponibles(
            TiltmeterView.idproyecto, tipo, TiltmeterView.TIPO)
        if not opciones:
            mostrar_mensaje("Umbrales", "No hay umbrales generales configurados.",
                            "advertencia")
            return

        if len(opciones) == 1:
            idcompo = opciones[0][0]
        else:
            estado, idcompo = Personalizacion.dialogoSeleccionUmbralGeneral(opciones)
            if not estado or idcompo is None:
                return

        TiltmeterView.umbral_componente = idcompo
        TiltmeterView.dibujarUmbrales(tipo)

    @staticmethod
    def dibujarUmbrales(tipo, marcados=None):
        if tipo == "versus":
            return
        widget = TiltmeterView._widget()

        # Si se eligió un umbral general con la brocha
        if TiltmeterView.umbral_componente is not None:
            umbrales = UmbralController.ctrlObtenerUmbralesInstrumentacion(
                TiltmeterView.idproyecto, TiltmeterView.umbral_componente,
                tipo, TiltmeterView.TIPO)
            if umbrales:
                GraficarUmbrales.draw_on_widget(widget, umbrales, 1, 'y', 'linea')
            return

        # Personalizado: solo con un tiltmeter marcado
        if marcados and len(marcados) == 1 and len(marcados[0][1]) == 1:
            idequipo = InstrumentacionController.ctrlObtenerIdequipoInstrumentacion(
                marcados[0][1][0][1])
            if idequipo:
                graficarUmbralesPersonalizado(
                    widget, 1, TiltmeterView.idproyecto, idequipo, tipo,
                    TiltmeterView.TIPO, 'y', 'linea', silencioso=True)
                
    @staticmethod
    def iniciarAsistenteVoz(tree):
        lista = EquiposTiltmeter.obtener_todos_elementos_marcados(tree)
        marcados = TiltmeterView.obtenerListaEquiposMarcados(lista) if lista else []
        if not marcados:
            return
        boton = TiltmeterView.main.findChild(QPushButton, "btn_voz_tiltmeter")
        tipo = TiltmeterView.main.findChild(
            QComboBox, "cb_tipo_graficas_tiltmeter").currentData()
        boton.setEnabled(False)
        threading.Thread(target=AsistenteVoz.analizarTiltmeter,
                         args=(TiltmeterView.idproyecto, marcados, tipo, boton),
                         daemon=True).start()