from PySide6.QtCore import Qt, QTimer
from datetime import datetime
from PySide6.QtWidgets import (QWidget, QTreeWidget, QPushButton, QComboBox, QLineEdit)
from modules.acelerografos.graficarAcelerografos import procesar_grafica_acelerografos
from modules.acelerografos.graficarAcelerografos import limpiar_widget
from controllers.AcelerografoController import AcelerografoController
from controllers.ConfiguracionController import ConfiguracionController
from modules.datos.equiposAcelerografos import EquiposAcelerografos
from utils.common.metodosGenerales import MetodosGenerales
from utils.shared.personalizacion import Personalizacion
from modules.empresa.softwareconfiguracion import SoftwareConfiguracion
from utils.shared.guardarImagenReporte import ReporteImage
from utils.shared.graficareporte import GraficaReporte
from utils.shared.asistentedevoz import AsistenteVoz
from modules.acelerografos.graficarArchivos import procesar_aceleraciones_txt, procesar_graficos_acelerografos
from modules.acelerografos.graficarArchivos import generar_csvs_para_fecha
from utils.shared.graficarUmbrales import GraficarUmbrales
from controllers.UmbralController import UmbralController
from utils.common.alertas import mostrar_mensaje
from utils.generic.graficarumbralespersonalizados import graficarUmbralesPersonalizado
from modules.acelerografos.graficarAcelerografos import procesar_grafica_acelerografos, procesar_grafica_eventos
from modules.acelerografos.graficarAcelerografos import limpiar_widget

class AcelerografosView:
    main = None
    idproyecto = None
    nameproyecto = "SIN PROYECTO"
    estadochecklist = True
    estadoPagina = True
    umbral_activo_acelerografos = False
    umbrales_cache = None
    umbral_modo = None
    umbral_general_componente = None
    fechainicial, fechafinal = MetodosGenerales.obtenerRangoFechas(365)
    fechaacelero = datetime.strptime(fechainicial, "%Y-%m-%d %H:%M:%S")
    solofechaacelero = str(fechaacelero.date())
    acelerografofecha = solofechaacelero
    horainicial = "00:00:00"
    horafinal = "23:59:59"
    timer_busqueda = None
    ruta_evento = None             # ruta del evento al que se hizo clic
    fecha_evento = None 
    TIPOS_TXT = ("ACE", "AVE", "ADE")
    UNIDADES_POR_TIPO = {
        "AMA": [("Magnitud", "magnitud")],
        "AEV": [("Gravedad (g)", "g"), ("cm/s²", "cm/s²")],
        "ACE": [("m/s²", "m/s²"), ("cm/s²", "cm/s²"), ("g", "g"), ("mg", "mg")],
        "AVE": [("m/s", "m/s"), ("cm/s", "cm/s"), ("mm/s", "mm/s")],
        "ADE": [("m", "m"), ("cm", "cm"), ("mm", "mm")],
    }
    UNIDAD_DEFECTO = {"AEV": "cm/s²", "ACE": "cm/s²", "AVE": "cm/s", "ADE": "cm"}

    def inicializarVistaAcelerografos(main, proyectoid, proyectoname, fechaini, fechafin):
        AcelerografosView.main = main
        AcelerografosView.idproyecto = proyectoid
        AcelerografosView.nameproyecto = proyectoname
        AcelerografosView.fechainicial, AcelerografosView.fechafinal = fechaini, fechafin
        if AcelerografosView.estadochecklist:
            tree_widget = main.findChild(QTreeWidget, "tree_actual_acelerografos")
            tree_widget.setHeaderLabels([AcelerografosView.nameproyecto.upper()])
            EquiposAcelerografos.inicializar_lista_equipos(tree_widget, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            AcelerografosView.estadochecklist = False
        if AcelerografosView.estadoPagina:
            tree_actual =  AcelerografosView.main.findChild(QTreeWidget, "tree_actual_acelerografos")
            tree_actual.itemClicked.connect(AcelerografosView.checkProyectoActualAcelerografos)
            # --- Buscador de equipos en el árbol ---
            buscador_arbol = AcelerografosView.main.findChild(QLineEdit, "input_buscar_acelerografos")
            if buscador_arbol is None:
                buscador_arbol = QLineEdit()
                buscador_arbol.setObjectName("input_buscar_acelerografos")
                buscador_arbol.setPlaceholderText("Buscar equipo...")
                layout_padre = tree_actual.parentWidget().layout()
                if layout_padre is not None:
                    indice_tree = layout_padre.indexOf(tree_actual)
                    layout_padre.insertWidget(indice_tree, buscador_arbol)

                AcelerografosView.timer_busqueda = QTimer()
                AcelerografosView.timer_busqueda.setSingleShot(True)
                AcelerografosView.timer_busqueda.timeout.connect(
                    lambda: EquiposAcelerografos.filtrarArbolPorTexto(tree_actual, buscador_arbol.text())
                )
                buscador_arbol.textChanged.connect(
                    lambda: (AcelerografosView.timer_busqueda.stop(),
                                AcelerografosView.timer_busqueda.start(250))
                )
            
            tree_actual.setContextMenuPolicy(Qt.CustomContextMenu)
            tree_actual.customContextMenuRequested.connect(AcelerografosView.clicderechoProyectoActualAcelerografos)
            # CARGAR COMBO TIPO DE GRÁFICAS
            comboAcelerografos_grafico = main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
            tiposacelerografo = {
                "Magnitud de eventos": "AMA",
                "Aceleración de eventos": "AEV",
                "Aceleración": "ACE",
                "Velocidad": "AVE",
                "Desplazamiento": "ADE",
            }
            for valor, id in tiposacelerografo.items():
                comboAcelerografos_grafico.addItem(valor, id)

            # --- Combo de unidades (si no existe en el .ui, se crea al lado del de tipos) ---
            combo_unidad = main.findChild(QComboBox, "cb_unidad_acelerografos")
            if combo_unidad is None:
                combo_unidad = QComboBox()
                combo_unidad.setObjectName("cb_unidad_acelerografos")
                combo_unidad.setMinimumWidth(110)
                layout_combo = comboAcelerografos_grafico.parentWidget().layout()
                if layout_combo is not None and hasattr(layout_combo, "insertWidget"):
                    idx = layout_combo.indexOf(comboAcelerografos_grafico)
                    if idx >= 0:
                        layout_combo.insertWidget(idx + 1, combo_unidad)
                    else:
                        layout_combo.addWidget(combo_unidad)
                else:
                    combo_unidad.setParent(comboAcelerografos_grafico.parentWidget())
                    combo_unidad.show()
            AcelerografosView.cargarUnidadesAcelerografos()

            comboAcelerografos_grafico.activated.connect(lambda: AcelerografosView.alCambiarTipoGrafico(tree_actual))
            combo_unidad.activated.connect(lambda: AcelerografosView.obtenerMostrarAcelerografosMarcados(tree_actual))

            # Botones
            widget_grafico = main.findChild(QWidget, "widget_acelerografos")
            btn_refrescar_acelerografos = main.findChild(QPushButton, "btn_refrescar_vista_acelerografos")
            btn_refrescar_acelerografos.clicked.connect(lambda: AcelerografosView.obtenerMostrarAcelerografosMarcados(tree_actual))
            btnEjesacelero = main.findChild(QPushButton, "btn_ejes_acelerografos")
            btnEjesacelero.clicked.connect(lambda: AcelerografosView.mostrarModalConfiguracionEjes(tree_actual))
            btn_guardar_grafico_reporte = main.findChild(QPushButton, "btn_reporte_grafica_acelerografos")
            btn_guardar_grafico_reporte.clicked.connect(lambda: AcelerografosView.mostrarDialogoReporteAcelerografos(tree_actual, widget_grafico, "Anexos"))
            btnReporteGeneral = main.findChild(QPushButton, "btn_imagen_acelerografos")
            btnReporteGeneral.clicked.connect(lambda: AcelerografosView.mostrarDialogoReporteAcelerografos(tree_actual, widget_grafico, "General"))
            btnAsistenteVoz = AcelerografosView.main.findChild(QPushButton, "btn_voz_acelerografos")
            btnAsistenteVoz.clicked.connect(lambda: AcelerografosView.iniciarAsistenteVozAcelerografos(tree_actual, btnAsistenteVoz))
            btngenerarcsv = main.findChild(QPushButton, "btn_generar_csv")
            btngenerarcsv.clicked.connect(lambda:AcelerografosView.generar_csv(tree_actual))
            btnUmbralAcelero = main.findChild(QPushButton, "btn_umbral_acelerografo")
            btnUmbralAcelero.clicked.connect(AcelerografosView.graficarUmbralesAcelerografos)
            
            # BOTÓN UMBRAL PERSONALIZADO - CON VALIDACIÓN
            btnAplicarUmbralPersonalizado = main.findChild(QPushButton, "btn_umbral_personalizado_A")
            if btnAplicarUmbralPersonalizado:
                btnAplicarUmbralPersonalizado.clicked.connect(AcelerografosView.pintarUmbralesPersonalizado)
            
            AcelerografosView.estadoPagina = False
    
    def generar_csv(tree_actual):
        comboAcelerografos_grafico = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
        tipografica = comboAcelerografos_grafico.currentData()
        idacelerografo, unidadg = None, False
        if tipografica == "AAG":
            tipografica = 'AAC'
            unidadg = True
        elif tipografica == "ACE":
            tipografica = 'AAC'
            unidadg = (AcelerografosView._unidadActual() == 'g')
        lista = EquiposAcelerografos.obtener_todos_elementos_marcados(tree_actual)
        if lista:
            aceleromarcados = AcelerografosView.obtenerListaEquiposMarcados(lista, "Acelerógrafos")
            nombre_acelerografo = None
            for componente, listaacelero in aceleromarcados:
                for acelero in listaacelero:
                    idacelerografo = acelero[2]
                    nombre_acelerografo = acelero[0]
            if idacelerografo:
                def _a_datetime(valor):
                    if isinstance(valor, datetime):
                        return valor
                    return datetime.strptime(valor, "%Y-%m-%d %H:%M:%S")

                fechafinal = _a_datetime(AcelerografosView.fechafinal)
                fechainicial = _a_datetime(AcelerografosView.fechainicial)
                año = fechafinal.year
                dia_del_anio = fechafinal.timetuple().tm_yday
                añodia = (año, dia_del_anio)
                hora_inicio = fechainicial.strftime("%H:%M:%S")
                hora_fin = fechafinal.strftime("%H:%M:%S")
                horario = (hora_inicio, hora_fin)
                if hora_inicio > hora_fin:
                    hora_inicio = fechafinal.strftime("%H:%M:%S")
                    hora_fin = fechainicial.strftime("%H:%M:%S")
                generar_csvs_para_fecha(AcelerografosView.idproyecto, idacelerografo, tipografica, añodia, horario, unidadg, nombre_acelerografo)

    @staticmethod
    def _calcularUnimedidaUmbral(tipo):
        """Calcula la unidad de medida según tipo de gráfico"""
        return 1

    # ========== UMBRALES PERSONALIZADOS (BOTÓN MANUAL) ==========
    @staticmethod
    def pintarUmbralesPersonalizado():
        """Botón manual para aplicar umbral personalizado"""
        if not AcelerografosView.idproyecto:
            return
        
        combo_tipo_grafico = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
        tipo = combo_tipo_grafico.currentData()
        
        treeWidget = AcelerografosView.main.findChild(QTreeWidget, "tree_actual_acelerografos")
        lista = EquiposAcelerografos.obtener_todos_elementos_marcados(treeWidget)
        if not lista:
            return
        
        aceleromarcados = AcelerografosView.obtenerListaEquiposMarcados(lista, "Acelerógrafos")
        if len(aceleromarcados) != 1:
            mostrar_mensaje("Umbrales Personalizados", 
                        "Debe seleccionar exactamente un acelerógrafo.", 
                        "advertencia")
            return

        componente, lista_acelero = aceleromarcados[0]
        if not lista_acelero:
            return
            
        try:
            idequipo = int(lista_acelero[0][2])
        except Exception:
            idequipo = lista_acelero[0][2]

        widget_grafico = AcelerografosView.main.findChild(QWidget, "widget_acelerografos")
        unimedida = AcelerografosView._calcularUnimedidaUmbral(tipo)

        # Llamar SIN silencioso (muestra el diálogo)
        pintado = graficarUmbralesPersonalizado(
            widget_grafico, unimedida,
            AcelerografosView.idproyecto, idequipo, tipo, 'ACELEROGRAFO',
            'y', 'color'
        )
        
        if pintado:
            AcelerografosView.umbral_modo = "PERSONALIZADO"
            AcelerografosView.umbral_activo_acelerografos = True

    # ========== UMBRALES GENERALES ==========
    @staticmethod
    def graficarUmbralesAcelerografos():
        widget_grafico = AcelerografosView.main.findChild(QWidget, "widget_acelerografos")

        # Toggle real
        pintado = GraficarUmbrales.clean_on_widget(widget_grafico, 'color', tipo="ACELEROGRAFOS")
        if pintado:
            AcelerografosView.umbral_modo = None
            AcelerografosView.umbral_general_componente = None
            AcelerografosView.umbral_activo_acelerografos = False
            AcelerografosView.umbrales_cache = None
            return

        tree_widget = AcelerografosView.main.findChild(QTreeWidget, "tree_actual_acelerografos")
        lista = EquiposAcelerografos.obtener_todos_elementos_marcados(tree_widget)
        if not lista:
            return

        aceleromarcados = AcelerografosView.obtenerListaEquiposMarcados(lista, "Acelerógrafos")
        if not aceleromarcados:
            return

        combo_tipo = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
        tipo = combo_tipo.currentData()

        opciones = UmbralController.ctrlListarUmbralesGeneralesDisponibles(
            AcelerografosView.idproyecto, tipo, 'ACELEROGRAFO')
        if not opciones:
            mostrar_mensaje("Umbrales", "No hay umbrales generales configurados.", "advertencia")
            return

        # Seleccionar componente
        if len(opciones) == 1:
            idcompo = opciones[0][0]
        else:
            estado, idcompo = Personalizacion.dialogoSeleccionUmbralGeneral(opciones)
            if not estado or idcompo is None:
                return

        # GUARDAR la selección
        AcelerografosView.umbral_general_componente = idcompo
        AcelerografosView.umbral_modo = "GENERAL"
        AcelerografosView._dibujarUmbralesGenerales(aceleromarcados)

    @staticmethod
    def _dibujarUmbralesGenerales(aceleromarcados=None):
        """Redibuja umbrales generales usando la selección ya guardada"""
        widget_grafico = AcelerografosView.main.findChild(QWidget, "widget_acelerografos")
        GraficarUmbrales.clean_on_widget(widget_grafico, 'color', tipo="ACELEROGRAFOS")
        
        if aceleromarcados is None:
            tree_widget = AcelerografosView.main.findChild(QTreeWidget, "tree_actual_acelerografos")
            lista = EquiposAcelerografos.obtener_todos_elementos_marcados(tree_widget)
            aceleromarcados = AcelerografosView.obtenerListaEquiposMarcados(lista, "Acelerógrafos")
        
        if not aceleromarcados:
            return

        combo_tipo = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
        tipo = combo_tipo.currentData()
        
        idcompo = AcelerografosView.umbral_general_componente
        if idcompo is None:
            componente, _ = aceleromarcados[0]
            idcompo = componente[1]
        
        umbrales = UmbralController.ctrlObtenerUmbralesInstrumentacion(
            AcelerografosView.idproyecto, idcompo, tipo, 'ACELEROGRAFO')
        
        if not umbrales:
            AcelerografosView.umbral_modo = None
            AcelerografosView.umbral_activo_acelerografos = False
            return

        unimedida = AcelerografosView._calcularUnimedidaUmbral(tipo)
        GraficarUmbrales.draw_on_widget(widget_grafico, umbrales, unimedida, 'y', 'color', tipo="ACELEROGRAFOS")
        AcelerografosView.umbral_activo_acelerografos = True

    @staticmethod
    def _aplicarUmbralPersonalizado(aceleromarcados):
        """Intenta aplicar umbral personalizado si hay exactamente 1 acelerógrafo (automático/silencioso)"""
        widget_grafico = AcelerografosView.main.findChild(QWidget, "widget_acelerografos")

        if len(aceleromarcados) != 1:
            AcelerografosView.umbral_activo_acelerografos = False
            AcelerografosView.umbral_modo = None
            return False

        componente, lista_acelero = aceleromarcados[0]
        if not lista_acelero:
            AcelerografosView.umbral_activo_acelerografos = False
            AcelerografosView.umbral_modo = None
            return False
            
        try:
            idequipo = int(lista_acelero[0][2])
        except Exception:
            idequipo = lista_acelero[0][2]

        combo_tipo = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
        tipo = combo_tipo.currentData()
        unimedida = AcelerografosView._calcularUnimedidaUmbral(tipo)

        # LLAMAR CON silencioso=True (automático, sin diálogo)
        pintado = graficarUmbralesPersonalizado(
            widget_grafico, unimedida, AcelerografosView.idproyecto, idequipo,
            tipo, 'ACELEROGRAFO', 'y', 'color', silencioso=True
        )

        if pintado:
            AcelerografosView.umbral_activo_acelerografos = True
            AcelerografosView.umbral_modo = "PERSONALIZADO"
            return True

        AcelerografosView.umbral_activo_acelerografos = False
        AcelerografosView.umbral_modo = None
        return False

    @staticmethod
    def _repintarUmbrales(aceleromarcados):
        """Repinta umbrales después de redibujar el gráfico"""
        if AcelerografosView.umbral_modo == "GENERAL":
            AcelerografosView._dibujarUmbralesGenerales(aceleromarcados)
        else:
            # Intentar personalizado primero
            pintado = AcelerografosView._aplicarUmbralPersonalizado(aceleromarcados)
            # Si falla y hay más de 1, fallback a general
            if not pintado and len(aceleromarcados) > 1:
                AcelerografosView._dibujarUmbralesGenerales(aceleromarcados)

    @staticmethod
    def _tipoAcelerografo(aceleromarcados):
        """Devuelve el tipo (MAGNITUD, XML, FTP_API) del último acelerógrafo marcado."""
        ultimo = None
        for componente, listaacelero in aceleromarcados:
            for acelero in listaacelero:
                ultimo = acelero
        if ultimo is None:
            return None
        info = AcelerografoController.ctrlObtenerInfoAcelerografo(ultimo[1])
        return info[-1] if info else None

    @staticmethod
    def _esAcelerografoXML(aceleromarcados):
        """True si el acelerógrafo que se grafica (el último marcado) es de tipo XML."""
        return AcelerografosView._tipoAcelerografo(aceleromarcados) == "XML"

    @staticmethod
    def filtroHorasDisponible():
        """True si el filtro de horas debe estar activo:
        tipo ACE/AVE/ADE y el acelerógrafo marcado es XML."""
        combo = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
        if combo is None or combo.currentData() not in AcelerografosView.TIPOS_TXT:
            return False
        tree = AcelerografosView.main.findChild(QTreeWidget, "tree_actual_acelerografos")
        lista = EquiposAcelerografos.obtener_todos_elementos_marcados(tree)
        if not lista:
            return False
        marcados = AcelerografosView.obtenerListaEquiposMarcados(lista, "Acelerógrafos")
        return len(marcados) == 1 and AcelerografosView._esAcelerografoXML(marcados)

    @staticmethod
    def iniciarAsistenteVozAcelerografos(tree_actual, boton_voz):
        if not AcelerografosView.idproyecto:
            return

        lista = EquiposAcelerografos.obtener_todos_elementos_marcados(tree_actual)
        aceleromarcados = []
        if lista:
            aceleromarcados = AcelerografosView.obtenerListaEquiposMarcados(lista, "Acelerógrafos")

        if not aceleromarcados:
            mostrar_mensaje("Asistente de voz", "Debe seleccionar un acelerógrafo.", "advertencia")
            return

        boton_voz.setEnabled(False)

        def _hablar():
            try:
                AsistenteVoz.analizarAcelerografos(
                    AcelerografosView.idproyecto, aceleromarcados,
                    AcelerografosView.fechainicial, AcelerografosView.fechafinal,
                    boton_voz)
            except Exception as e:
                import traceback
                traceback.print_exc()
                mostrar_mensaje("Asistente de voz", f"No se pudo analizar: {e}", "advertencia")
            finally:
                boton_voz.setEnabled(True)

        # Pequeña espera para que el botón se vea deshabilitado antes de hablar
        QTimer.singleShot(100, _hablar)
    
    def checkProyectoActualAcelerografos(parent_item, column):
        AcelerografosView.ruta_evento = None
        AcelerografosView.fecha_evento = None
        treeWidget =  AcelerografosView.main.findChild(QTreeWidget, "tree_actual_acelerografos")
        EquiposAcelerografos.validarMarcadoCheckbox(parent_item, column, treeWidget, lambda: AcelerografosView.obtenerMostrarAcelerografosMarcados(treeWidget))
        
    def clicderechoProyectoActualAcelerografos(point):
        treeWidget =  AcelerografosView.main.findChild(QTreeWidget, "tree_actual_acelerografos")
        EquiposAcelerografos.validarOpcionesMenuCheckbox(point, treeWidget, AcelerografosView.reiniciarVistasAfectadas)
    
    def reiniciarVistasAfectadas(tipoequipo="Todos"):
        from views.datos_view import DatosView
        from views.visor_view import VisorView
        from views.desplazamiento_view import DesplazamientoView
        from views.velocidad_view import VelocidadView
        from views.inclinometros_view import InclinometrosView
        from views.piezometros_view import PiezometrosView
        from views.celdas_view import CeldasView
        from views.sondajestdr_view import SondajetdrView
        from views.analisis_view import AnalisisView
        if tipoequipo == "Acelerógrafo":
            DatosView.reiniciarVistaDatos(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            VisorView.reiniciarVistaVisor(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
        else:
            DatosView.reiniciarVistaDatos(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            VisorView.reiniciarVistaVisor(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            DesplazamientoView.reiniciarVistaDesplazamiento(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            VelocidadView.reiniciarVistaVelocidad(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            InclinometrosView.reiniciarVistaInclinometros(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            PiezometrosView.reiniciarVistaPiezometros(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            CeldasView.reiniciarVistaCeldas(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            SondajetdrView.reiniciarVistaTDR(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
            AnalisisView.reiniciarVistaAnalisis(AcelerografosView.main, AcelerografosView.idproyecto, AcelerografosView.nameproyecto)
    
    def obtenerMostrarAcelerografosMarcados(tree_actual):
        lista = EquiposAcelerografos.obtener_todos_elementos_marcados(tree_actual)
        if lista:
            aceleromarcados = AcelerografosView.obtenerListaEquiposMarcados(lista, "Acelerógrafos")
            if len(aceleromarcados) == 1:
                AcelerografosView.graficarAcelerografosMarcados(aceleromarcados)
            else:
                AcelerografosView.limpiarGraficaAcelerografos()
        else:
            AcelerografosView.limpiarGraficaAcelerografos()
    
    def obtenerListaEquiposMarcados(lista, tipolista):
        equiposmarcados = []
        for region, instrumentos in lista.items():
            for tipo, lista_equipos in instrumentos.items():
                if tipo[0] == tipolista:
                    equiposmarcados.append((region, lista_equipos))
        return equiposmarcados
            
    def graficarAcelerografosMarcados(aceleromarcados):
        comboAcelerografos_grafico = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
        tipografica = comboAcelerografos_grafico.currentData()
        widget_acelerografos = AcelerografosView.main.findChild(QWidget, "widget_acelerografos")
        AcelerografosView.limpiarGraficaAcelerografos()

        graficado_exitoso = False

        es_xml = False
        if tipografica in AcelerografosView.TIPOS_TXT:
            tipo_equipo = AcelerografosView._tipoAcelerografo(aceleromarcados)
            # MAGNITUD: Aceleración, Velocidad y Desplazamiento quedan vacías
            if tipo_equipo == "MAGNITUD":
                mostrar_mensaje("Acelerógrafos",
                                "Este acelerógrafo es de tipo Magnitud; use Magnitud de eventos o Aceleración de eventos.",
                                "advertencia")
                return   # la gráfica ya se limpió al inicio de la función
            es_xml = tipo_equipo == "XML"

        if tipografica in AcelerografosView.TIPOS_TXT and not es_xml:
            idacelerografo, nombre_acelerografo = None, None
            for componente, listaacelero in aceleromarcados:
                for acelero in listaacelero:
                    idacelerografo = acelero[2]
                    nombre_acelerografo = acelero[0]
            if idacelerografo:
                procesar_aceleraciones_txt(
                    widget_acelerografos, AcelerografosView.idproyecto,
                    idacelerografo, nombre_acelerografo,
                    ruta_directa=AcelerografosView.ruta_evento,
                    tipo=tipografica,
                    fecha=AcelerografosView.fecha_evento,
                    unidad=AcelerografosView._unidadActual())
                graficado_exitoso = True

        elif tipografica in ("AMA", "AEV"):  # Magnitud / Eventos
            config = SoftwareConfiguracion.obtenerDataSoftware()
            filtrado = config[16]
            es_evento = tipografica == "AEV"

            # Tipo del equipo marcado (MAGNITUD, XML o FTP_API)
            tipos_equipo = set()
            for componente, listaacelero in aceleromarcados:
                for acelero in listaacelero:
                    info = AcelerografoController.ctrlObtenerInfoAcelerografo(acelero[1])
                    if info:
                        tipos_equipo.add(info[-1])

            # XML: estas dos gráficas quedan vacías
            if "XML" in tipos_equipo:
                mostrar_mensaje("Acelerógrafos", "Este acelerógrafo es de tipo XML; use Aceleración, Velocidad o Desplazamiento.", "advertencia")
                return   # la gráfica ya se limpió al inicio de la función

            # FTP/API: Magnitud de eventos queda vacía, Aceleración de eventos sí se muestra
            if "FTP_API" in tipos_equipo and not es_evento:
                mostrar_mensaje("Acelerógrafos",
                                "Este acelerógrafo es de tipo FTP/API; use Aceleración de eventos.",
                                "advertencia")
                return

            modo_magnitud = es_evento and "MAGNITUD" in tipos_equipo

            if filtrado == 0:  # sin fechas
                datos = AcelerografoController.ctrlObtenerMagnitud(
                    AcelerografosView.idproyecto, aceleromarcados, incluir_ejes=es_evento)
            else:
                datos = AcelerografoController.ctrlObtenerMagnitudFechas(
                    AcelerografosView.idproyecto, aceleromarcados,
                    AcelerografosView.fechainicial, AcelerografosView.fechafinal, incluir_ejes=es_evento)
            
            print ("Datos", datos)

            if datos and len(datos) > 0:
                funcion = procesar_grafica_eventos if es_evento else procesar_grafica_acelerografos
                extra = {'on_click': AcelerografosView.abrirAceleracionDesdeEvento,
                         'unidad': AcelerografosView._unidadActual() or 'cm/s²',
                         'modo_magnitud': modo_magnitud} if es_evento else {}
                if filtrado == 0:
                    funcion(widget_acelerografos, AcelerografosView.idproyecto, datos, tipo=tipografica, **extra)
                else:
                    funcion(widget_acelerografos, AcelerografosView.idproyecto, datos,
                            AcelerografosView.fechainicial, AcelerografosView.fechafinal,
                            tipo=tipografica, **extra)
                graficado_exitoso = True
                
        else:  # XML: ACELERACION, VELOCIDAD, DESPLAZAMIENTO (con filtro de horas)
            idacelerografo = None
            nombre_acelerografo = None
            graficatipo = "AAC" if tipografica == "ACE" else tipografica
            unidadg = (tipografica == "ACE" and AcelerografosView._unidadActual() == "g")

            for componente, listaacelero in aceleromarcados:
                for acelero in listaacelero:
                    idacelerografo = acelero[2]
                    nombre_acelerografo = acelero[0]

            if idacelerografo:
                fechafinal = datetime.strptime(AcelerografosView.acelerografofecha, "%Y-%m-%d")
                añodia = (fechafinal.year, fechafinal.timetuple().tm_yday)

                resultado = procesar_graficos_acelerografos(
                    widget_acelerografos, graficatipo, AcelerografosView.idproyecto,
                    idacelerografo, nombre_acelerografo, unidadg, añodia,
                    AcelerografosView.horainicial, AcelerografosView.horafinal,
                    unidad=AcelerografosView._unidadActual())
                graficado_exitoso = resultado is not False
        
        # REPINTAR UMBRALES (igual que inclinómetros)
        if graficado_exitoso:
            AcelerografosView._repintarUmbrales(aceleromarcados)
    
    def limpiarGraficaAcelerografos():
        widget_acelerografos = AcelerografosView.main.findChild(QWidget, "widget_acelerografos")
        limpiar_widget(widget_acelerografos)
        GraficarUmbrales.clean_on_widget(widget_acelerografos, 'color', tipo="ACELEROGRAFOS")
        AcelerografosView.umbral_activo_acelerografos = False
        AcelerografosView.umbral_modo = None
        AcelerografosView.umbral_general_componente = None
        AcelerografosView.umbrales_cache = None
    
    def mostrarDialogoReporteAcelerografos(treeWidget, widget_grafico, tiporeporte):
        if AcelerografosView.idproyecto:
            lista = EquiposAcelerografos.obtener_todos_elementos_marcados(treeWidget)
            if lista:
                tipografico = "SISMO"
                titulografica = "Magnitud Acelerógrafo"
                tipoequipo = "Acelerografo"
                if tiporeporte == "General":
                    GraficaReporte.mostrarDialogoImagenVisor(widget_grafico, "Acelerografos", tipografico, titulografica, AcelerografosView.idproyecto, tipoequipo)
                else:
                    ReporteImage.modalImagenReporte(widget_grafico, "Acelerografos", tipografico, titulografica, AcelerografosView.idproyecto, tipoequipo)
    
    def actualizarVistaAcelerografos(fechaini, fechafin, acelerofofecha, horainicio, horafin):
        AcelerografosView.fechainicial = fechaini
        AcelerografosView.fechafinal = fechafin
        AcelerografosView.acelerografofecha = acelerofofecha
        AcelerografosView.horainicial = horainicio
        AcelerografosView.horafinal = horafin
        if AcelerografosView.idproyecto:
            treeWidget =  AcelerografosView.main.findChild(QTreeWidget, "tree_actual_acelerografos")
            AcelerografosView.obtenerMostrarAcelerografosMarcados(treeWidget)

    def cargarUnidadesAcelerografos():
        combo_tipo = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
        combo_unidad = AcelerografosView.main.findChild(QComboBox, "cb_unidad_acelerografos")
        if combo_tipo is None or combo_unidad is None:
            return
        tipo = combo_tipo.currentData()
        combo_unidad.blockSignals(True)
        combo_unidad.clear()
        for etiqueta, valor in AcelerografosView.UNIDADES_POR_TIPO.get(tipo, []):
            combo_unidad.addItem(etiqueta, valor)
        idx = combo_unidad.findData(AcelerografosView.UNIDAD_DEFECTO.get(tipo))
        if idx >= 0:
            combo_unidad.setCurrentIndex(idx)
        combo_unidad.setEnabled(combo_unidad.count() > 1)
        combo_unidad.blockSignals(False)

    def alCambiarTipoGrafico(tree_actual):
        AcelerografosView.cargarUnidadesAcelerografos()
        AcelerografosView.obtenerMostrarAcelerografosMarcados(tree_actual)

    def _unidadActual():
        combo = AcelerografosView.main.findChild(QComboBox, "cb_unidad_acelerografos")
        return combo.currentData() if combo is not None else None
    
    def reiniciarVistaAcelerografos(main, proyecto_id, proyecto_name):
        AcelerografosView.ruta_evento = None
        AcelerografosView.fecha_evento = None
        # reiniciar variables
        AcelerografosView.main = main
        AcelerografosView.idproyecto = proyecto_id
        AcelerografosView.nameproyecto = proyecto_name
        AcelerografosView.estadochecklist = True
        AcelerografosView.umbral_activo_acelerografos = False
        AcelerografosView.umbral_modo = None
        AcelerografosView.umbral_general_componente = None
        AcelerografosView.umbrales_cache = None
        AcelerografosView.limpiarGraficaAcelerografos()
        
        # LIMPIAR EL BUSCADOR AL CAMBIAR DE PROYECTO
        buscador_arbol = main.findChild(QLineEdit, "input_buscar_acelerografos")
        if buscador_arbol is not None:
            buscador_arbol.blockSignals(True)
            buscador_arbol.clear()
            buscador_arbol.blockSignals(False)
    
    def mostrarModalConfiguracionEjes(treeWidget):
        lista = EquiposAcelerografos.obtener_todos_elementos_marcados(treeWidget)
        if lista:
            aceleromarcados = AcelerografosView.obtenerListaEquiposMarcados(lista, "Acelerógrafos")
            if len(aceleromarcados) > 0:
                comboAcelerografosGrafico = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
                tipo = comboAcelerografosGrafico.currentData()
                unidadtiempo, tipomedida  = 1, 1
                infoeje = ConfiguracionController.ctrlObtenerConfiguracionEje(AcelerografosView.idproyecto, "ACELEROGRAFOS", tipo)
                if infoeje:
                    ejeymin, ejeymax, ejeyprim, ejeysecu, interdias = infoeje[4], infoeje[5], infoeje[6], infoeje[7], infoeje[8]
                else:
                    ejeymin, ejeymax, ejeyprim, ejeysecu, interdias = 0, 0, 0, 0, 0
                estadoeje, minejey, maxejey, primario, secundario, dias = Personalizacion.dialogoConfiguracionEjesAcelerografo(ejeymin, ejeymax, ejeyprim, ejeysecu, interdias, tipomedida, unidadtiempo)
                if estadoeje:
                    # guardar configuracion
                    respuesta = ConfiguracionController.ctrlActualizarConfiguracionEjes(AcelerografosView.idproyecto, "ACELEROGRAFOS", tipo, minejey, maxejey, primario, secundario, dias, 0, 0)
                    if respuesta:
                        AcelerografosView.graficarAcelerografosMarcados(aceleromarcados)
    
    def abrirAceleracionDesdeEvento(ruta, nombre, fecha=None):
        ruta = (ruta or "").strip() if isinstance(ruta, str) else ""
        if not ruta:
            mostrar_mensaje("Aceleraciones", "Esta lectura no tiene una ruta registrada.", "advertencia")
            return
        AcelerografosView.ruta_evento = ruta
        AcelerografosView.fecha_evento = fecha

        def _ejecutar():
            combo = AcelerografosView.main.findChild(QComboBox, "cb_tipo_grafico_acelerografos")
            tipo = combo.currentData()
            if tipo not in AcelerografosView.TIPOS_TXT:
                idx = combo.findData("ACE")
                if idx >= 0:
                    combo.setCurrentIndex(idx)
                tipo = "ACE"
                AcelerografosView.cargarUnidadesAcelerografos()
            widget = AcelerografosView.main.findChild(QWidget, "widget_acelerografos")
            AcelerografosView.limpiarGraficaAcelerografos()
            procesar_aceleraciones_txt(widget, AcelerografosView.idproyecto, None, nombre,
                                       ruta_directa=ruta, tipo=tipo, fecha=fecha,
                                       unidad=AcelerografosView._unidadActual())
        QTimer.singleShot(0, _ejecutar)