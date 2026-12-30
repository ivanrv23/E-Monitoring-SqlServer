import platform
import sqlite3
from PySide6 import __version__ as pyside_version
from PySide6.QtCore import qVersion
from PySide6.QtUiTools import QUiLoader
from utils.common.rutasarchivos import resource_path
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QPushButton, QDialog, QVBoxLayout, QWidget, QComboBox, QLabel, QLineEdit, QDoubleSpinBox)
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from datetime import datetime
from controllers.CeldaController import CeldaController
from controllers.ProyectoController import ProyectoController

class ViewGeneral:
    
    def mostrarDialogoManualUsuario():
        loader = QUiLoader()
        ui_file_path = resource_path("ui/manualusuario.ui")
        ui_file = loader.load(ui_file_path, None)
        # Configurar el cuadro de diálogo
        dialog = QDialog()
        dialog.setWindowTitle("Manual de Usuario E-Monitoring")
        layout = QVBoxLayout()
        layout.addWidget(ui_file)
        dialog.setLayout(layout)
        # Obtener elementos para interactuar
        widgetPdf = dialog.findChild(QWidget, "widget_pdf_manual")
        botonaceptar = dialog.findChild(QPushButton, "btn_aceptar")
        botoncerrar = dialog.findChild(QPushButton, "btn_cerrar")

        def mostrarManualUsuarioPDF():
            documento = QPdfDocument(dialog)
            ruta = resource_path("resources/assets/UserManual.pdf")
            if documento.load(ruta) != QPdfDocument.Error.None_:
                print("Error al mostrar pdf manual usuario.")
                return
            visor = QPdfView(widgetPdf)
            visor.setPageMode(QPdfView.PageMode.MultiPage)
            visor.setZoomMode(QPdfView.ZoomMode.Custom)
            visor.setZoomFactor(0.95 * 72 / visor.logicalDpiX())
            visor.setPageSpacing(10)
            visor.setDocument(documento)
            layout_pdf = widgetPdf.layout() or QVBoxLayout(widgetPdf)
            layout_pdf.addWidget(visor)

        # leer y mostrar pdf
        mostrarManualUsuarioPDF()
        # Inicializar botones
        botonaceptar.clicked.connect(dialog.close)
        botoncerrar.clicked.connect(dialog.close)
        # mostrar dialogo
        dialog.exec()
    
    def mostrarDialogoAcercade(version):
        loader = QUiLoader()
        ui_file_path = resource_path("ui/acercadesoftware.ui")
        ui_file = loader.load(ui_file_path, None)
        # Configurar el cuadro de diálogo
        dialog = QDialog()
        dialog.setWindowTitle("Acerca de E-Monitoring")
        layout = QVBoxLayout()
        layout.addWidget(ui_file)
        dialog.setLayout(layout)
        # Obtener elementos para interactuar
        lbllogo = dialog.findChild(QLabel, "label_logo")
        lblcontenido = dialog.findChild(QLabel, "label_informacion")
        botoncerrar = dialog.findChild(QPushButton, "btn_cerrar")
        path_logo = resource_path("resources/logo.png")
        pixmap = QPixmap(path_logo)
        lbllogo.setPixmap(pixmap)
        anio = datetime.now().year
        contenido = (
            f"E-MONITORING {version} está soportado y desarrollado por EIGHA S.A.C.\n"
            f"Copyright © {anio} EIGHA S.A.C. Todos los derechos reservados.\n\n"
            f"Componentes de terceros:\n"
            f"Python {platform.python_version()}\n"
            f"Qt {qVersion()} y PySide6 {pyside_version} (LGPLv3)\n"
            f"Qt PDF (LGPLv3), que incluye PDFium\n"
            f"SQLite {sqlite3.sqlite_version} (dominio público)\n"
            f"Íconos de Font Awesome (CC BY 4.0), https://fontawesome.com\n\n"
            f"Este software está protegido por las leyes de derechos de autor.\n"
            f"Se prohíbe su reproducción o distribución no autorizada."
        )
        lblcontenido.setText(contenido)
        def cerrarInformacion():
            dialog.close()
        # Inicializar botones
        botoncerrar.clicked.connect(cerrarInformacion)
        # mostrar dialogo
        dialog.exec()
    
    def mostrarDialogoSoporte(version):
        loader = QUiLoader()
        ui_file_path = resource_path("ui/soporte.ui")
        ui_file = loader.load(ui_file_path, None)
        # Configurar el cuadro de diálogo
        dialog = QDialog()
        dialog.setWindowTitle("Soporte E-Monitoring")
        layout = QVBoxLayout()
        layout.addWidget(ui_file)
        dialog.setLayout(layout)
        # Obtener elementos para interactuar
        lbllogo = dialog.findChild(QLabel, "label_logo")
        lblcontenido = dialog.findChild(QLabel, "label_contenido")
        botoncerrar = dialog.findChild(QPushButton, "btn_cerrar")
        path_logo = resource_path("resources/logo.png")
        pixmap = QPixmap(path_logo)
        lbllogo.setPixmap(pixmap)
        anio = datetime.now().year
        lblcontenido.setText(f'E-MONITORING - Copyright © {anio}. \nVersión actual {version} \nPara acceder a los tutoriales detallados, guías paso a paso y \nrespuestas a preguntas frecuentes puedes ingresar a nuestros \ncanales oficiales. \nTutoriales: https://www.youtube.com \nSitio web: www.eigha.pe/e-monitoring \nSoporte técnico por correo electrónico las 24 horas: \nE-mail: emonitoring@eigha.pe')
        def cerrarInformacion():
            dialog.close()
        # Inicializar botones
        botoncerrar.clicked.connect(cerrarInformacion)
        # mostrar dialogo                                                                 
        dialog.exec()
    
    def mostrarDialogoRegistroCeldasAsentamiento(proyectoid):        
        loaderLoading = QUiLoader()        
        ui_file_path = resource_path("ui/registroceldas.ui")
        ui_file = loaderLoading.load(ui_file_path, None)
        dialogo = QDialog()
        dialogo.setWindowTitle("Nueva Celda de Asentamiento")
        layout_procesar_data = QVBoxLayout()
        layout_procesar_data.addWidget(ui_file)
        dialogo.setLayout(layout_procesar_data)
        # tools
        nombre_compo = dialogo.findChild(QComboBox, "combo_componente")
        nombre_celda = dialogo.findChild(QLineEdit, "nombre_celda")
        marca_celda = dialogo.findChild(QLineEdit, "marca_celda")
        modelo_celda = dialogo.findChild(QLineEdit, "modelo_celda")
        rango_celda = dialogo.findChild(QDoubleSpinBox, "dsb_rango_celda")
        frecuencia_inicial_celda = dialogo.findChild(QDoubleSpinBox, "dsb_frecuencia_inicial_celda")
        cf_celda = dialogo.findChild(QDoubleSpinBox, "dsb_cf_celda")
        cota_superficie_celda = dialogo.findChild(QDoubleSpinBox, "dsb_cota_superficie_celda")
        cota_fundacion_celda = dialogo.findChild(QDoubleSpinBox, "dsb_cota_fundacion_celda")
        coordenada_este_celda = dialogo.findChild(QDoubleSpinBox, "dsb_coordenada_este_celda")
        coordenada_norte_celda = dialogo.findChild(QDoubleSpinBox, "dsb_coordenada_norte_celda")
        cota_instalacion_celda = dialogo.findChild(QDoubleSpinBox, "dsb_cota_instalacion_celda")
        temperatura_inicial_celda = dialogo.findChild(QDoubleSpinBox, "dsb_temperatura_inicial_celda")
        tk_celda = dialogo.findChild(QDoubleSpinBox, "dsb_tk_celda")
        labelmensaje = dialogo.findChild(QLabel, "label_mensaje")
        combo_estados = dialogo.findChild(QComboBox, "combo_estados")
        combo_estados.addItem("Operativo", 1)
        combo_estados.addItem("Inoperativo", 0)
        boton_guardar = dialogo.findChild(QPushButton, f"btn_guardar_celda")
        if proyectoid:
            componentes = ProyectoController.ctrlObtenerComponentesProyecto(proyectoid)
            if componentes:
                for compo in componentes:
                    nombre_compo.addItem(str(compo[2]), str(compo[0]))
            else:
                nombre_compo.addItem("Sin Componentes")
                boton_guardar.setEnabled(False)
        else:
            nombre_compo.addItem("Sin Componentes")
            boton_guardar.setEnabled(False)
        def registrarCeldaAsentamiento():
            if nombre_celda and nombre_celda.text().strip():
                idcomponente = nombre_compo.currentData()
                celda_data = {
                    "proyecto": proyectoid,
                    "nombre_celda": nombre_celda.text(),
                    "marca_celda": marca_celda.text(),
                    "modelo_celda": modelo_celda.text(),
                    "serie_celda": modelo_celda.text(),
                    "rango_celda": rango_celda.value(),
                    "frecuencia_inicial": frecuencia_inicial_celda.value(),
                    "cf_celda": cf_celda.value(),
                    "cota_superficie_celda": cota_superficie_celda.value(),
                    "cota_fundacion_celda": cota_fundacion_celda.value(),
                    "coordenada_este_celda": coordenada_este_celda.value(),
                    "coordenada_norte_celda": coordenada_norte_celda.value(),
                    "cota_instalacion_celda": cota_instalacion_celda.value(),
                    "temperatura_inicial_celda": temperatura_inicial_celda.value(),
                    "tk_celda": tk_celda.value(),
                    "estado_celda": combo_estados.currentData()
                }
                # Llamar al método para guardar en la base de datos
                respuesta = CeldaController.ctrlRegistrarCelda(idcomponente, celda_data)
                if respuesta:
                    labelmensaje.setText("La celda se registró correctamente.")
                    labelmensaje.setStyleSheet("color: green;")
                    # Limpiar los inputs
                    nombre_celda.clear()
                    marca_celda.clear()
                    modelo_celda.clear()
                    rango_celda.setValue(0)
                    frecuencia_inicial_celda.setValue(0)
                    cf_celda.setValue(0)
                    cota_superficie_celda.setValue(0)
                    cota_fundacion_celda.setValue(0)
                    coordenada_este_celda.setValue(0)
                    coordenada_norte_celda.setValue(0)
                    cota_instalacion_celda.setValue(0)
                    temperatura_inicial_celda.setValue(0)
                    tk_celda.setValue(0)
                    combo_estados.setCurrentIndex(0)
                else:
                    labelmensaje.setText("Error al registrar la celda.")
                    labelmensaje.setStyleSheet("color: orange;")
            else:
                labelmensaje.setText("El nombre de la celda es obligatorio.")
                labelmensaje.setStyleSheet("color: red;")
        # conectar señales
        boton_guardar.clicked.connect(registrarCeldaAsentamiento)
        dialogo.exec()
