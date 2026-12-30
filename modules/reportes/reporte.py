import traceback
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QPushButton, QLabel, QLineEdit, QComboBox,
                               QHBoxLayout, QScrollArea, QWidget, QMessageBox)
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import Qt
from utils.common.rutasarchivos import resource_path
from utils.common.alertas import mostrar_mensaje
from utils.generic.cargariconos import cargarIcono
from utils.generic.listaiconos import ListaIconos
from utils.common.metodosGenerales import MetodosGenerales
from controllers.ReporteController import ReporteController

class Reporte:
    file_patch = None
    
    def registrarFirmaReportes(proyectoid):       
        Reporte.file_patch=None 
        loader = QUiLoader()
        ui_file_path = resource_path("ui/firmasresponsable.ui")
        ui_file = loader.load(ui_file_path, None)
        # Configurar el cuadro de diálogo
        dialog = QDialog()
        dialog.setWindowTitle("Registro de Firma")
        layout = QVBoxLayout()
        layout.addWidget(ui_file)
        dialog.setLayout(layout)
        label_firma = dialog.findChild(QLabel, "lb_vista_firma")
        nombrePluvio = dialog.findChild(QLineEdit, "input_nombre_firma")
        botonguardar = dialog.findChild(QPushButton, "btn_subir_firma")
        botonguardarfirma = dialog.findChild(QPushButton, "btn_guardar_firma")
        
        registrofirma = ReporteController.ctrlObtenerDatosFirma(proyectoid)
        if registrofirma:
            dialog.findChild(QLineEdit, "input_responsable").setText(str(registrofirma[2]))
            dialog.findChild(QLineEdit, "input_cargo").setText(str(registrofirma[3]))
            dialog.findChild(QLineEdit, "input_dni").setText(str(registrofirma[4]))
            dialog.findChild(QLineEdit, "input_cip").setText(str(registrofirma[5]))
            if registrofirma[6]:
                pixmap = MetodosGenerales.convertir_blob_a_pixmap(registrofirma[6])
                label_firma.setPixmap(pixmap)
                label_firma.setScaledContents(True)
        
        botonguardar.clicked.connect(lambda:Reporte.subirImagenfirma(nombrePluvio, label_firma))
        botonguardarfirma.clicked.connect(lambda:Reporte.guardarfirma(proyectoid, dialog))
        dialog.exec()
    
    def subirImagenfirma(nombrePluvio, label_firma):
        Reporte.file_patch = MetodosGenerales.cargarImagenLocal(label_firma, nombrePluvio)
        
    def guardarfirma(proyectoid,dialog):
        responsable = dialog.findChild(QLineEdit, "input_responsable").text().strip()
        cargo = dialog.findChild(QLineEdit, "input_cargo").text().strip()
        dni = dialog.findChild(QLineEdit, "input_dni").text().strip()
        cip = dialog.findChild(QLineEdit, "input_cip").text().strip()
        firma_reporte = MetodosGenerales.convertir_imagen_a_blob(Reporte.file_patch)
        if responsable != "" and dni != "":
            data = [responsable, cargo, dni, cip, firma_reporte]
            respuesta = ReporteController.ctrlRegistrarFirma(proyectoid, data)
            if respuesta:
                Reporte.file_patch = None
                dialog.close()
    
    def llenarComboComponentesReporte(proyectoid, main):
        cb_componentes_anexos = main.findChild(QComboBox, "cb_componentes_anexos")
        # Limpiar el combo antes de llenarlo
        cb_componentes_anexos.clear()
        # Obtener los componentes
        componentes = ReporteController.ctrlObtenerComponentes(proyectoid)
        # Verificar si la lista de componentes está vacía
        if componentes:
            for componente in componentes:
                id_componente,_,nombre_componente,_ = componente
                cb_componentes_anexos.addItem(nombre_componente,id_componente)

    # ------------------------------------------------------------------
    # LISTA DE IMÁGENES DEL REPORTE (Anexos y General)
    # ------------------------------------------------------------------
    def _blobDeFila(fila):
        """Busca el blob de la imagen dentro de la fila sin depender del índice de columna."""
        for valor in fila:
            if isinstance(valor, (bytes, bytearray, memoryview)) and len(valor) > 100:
                return bytes(valor)
        return None

    def _limpiarLayout(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                Reporte._limpiarLayout(item.layout())
                item.layout().deleteLater()

    def _crearFilaImagen(dialog, scroll_layout, fila_datos):
        id_imagen = fila_datos[0]
        fila_layout = QHBoxLayout()
        label_imagen = QLabel(dialog)
        label_imagen.setFixedSize(350, 200)
        label_imagen.setAlignment(Qt.AlignCenter)
        blob = Reporte._blobDeFila(fila_datos)
        pixmap = MetodosGenerales.convertir_blob_a_pixmap(blob) if blob else None
        if pixmap is not None and not pixmap.isNull():
            label_imagen.setPixmap(pixmap.scaled(350, 200, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            label_imagen.setText("No se pudo cargar la imagen")
        btn_borrar = QPushButton("Borrar", dialog)
        btn_borrar.setFixedSize(75, 50)
        cargarIcono(btn_borrar, ListaIconos.ICONOS["basura"])
        btn_borrar.clicked.connect(
            lambda *args, i=id_imagen, f=fila_layout: Reporte.borrarImagenFila(i, f, scroll_layout, dialog))
        fila_layout.addWidget(label_imagen)
        fila_layout.addWidget(btn_borrar)
        scroll_layout.addLayout(fila_layout)

    def _armarDialogoImagenes(main, idproyecto, tiporeporte, por_componente):
        dialog = QDialog(main)
        dialog.setWindowTitle("Lista de Imágenes Reporte")
        dialog.resize(560, 600)

        combo = None
        if por_componente:
            combo = QComboBox(dialog)
            componentes = ReporteController.ctrlObtenerComponentes(idproyecto)
            if componentes:
                for componente in componentes:
                    id_componente, _, nombre_componente, _ = componente
                    combo.addItem(nombre_componente, id_componente)

        encabezado_layout = QHBoxLayout()
        encabezado_imagen = QLabel("Imagen", dialog)
        encabezado_imagen.setAlignment(Qt.AlignCenter)
        encabezado_acciones = QLabel("Acciones", dialog)
        encabezado_acciones.setAlignment(Qt.AlignCenter)
        encabezado_layout.addWidget(encabezado_imagen)
        encabezado_layout.addWidget(encabezado_acciones)

        scroll_area = QScrollArea(dialog)
        scroll_area.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_area.setWidget(scroll_content)

        def mostrar_texto(texto):
            lbl = QLabel(texto, dialog)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setWordWrap(True)
            scroll_layout.addWidget(lbl)

        def actualizar():
            Reporte._limpiarLayout(scroll_layout)
            if combo is not None:
                claves = [combo.currentData()]
            else:
                # Al guardar, las imágenes se registran por id_componente (no por proyecto):
                # el General reúne las de todos los componentes del proyecto.
                componentes = ReporteController.ctrlObtenerComponentes(idproyecto) or []
                claves = [c[0] for c in componentes]
            if not claves or claves[0] is None:
                mostrar_texto("No hay componentes en el proyecto.")
                return
            try:
                lista = []
                for clave in claves:
                    filas = ReporteController.ctrlListarImagenesReportes(clave, tiporeporte)
                    print(f"[Reporte] listar componente={clave!r} tipo={tiporeporte!r} -> {len(filas) if filas else 0} filas")
                    if filas:
                        lista.extend(filas)
                if lista:
                    for fila in lista:
                        print([v if not isinstance(v, (bytes, bytearray, memoryview)) else "<blob>" for v in fila])
            except Exception as e:
                traceback.print_exc()
                mostrar_texto(f"Error al consultar las imágenes:\n{e}")
                return
            # Ocultar las del informe automático (su descripción empieza con "Período:")
            lista = [fila for fila in lista
                     if not any(isinstance(v, str) and v.startswith("Período:") for v in fila)]
            if not lista:
                mostrar_texto("No hay imágenes")
                return
            for fila in lista:
                try:
                    Reporte._crearFilaImagen(dialog, scroll_layout, fila)
                except Exception:
                    traceback.print_exc()
            scroll_layout.addStretch()

        if combo is not None:
            combo.currentIndexChanged.connect(actualizar)

        layout = QVBoxLayout()
        if combo is not None:
            layout.addWidget(combo)
        layout.addLayout(encabezado_layout)
        layout.addWidget(scroll_area)
        dialog.setLayout(layout)
        actualizar()
        dialog.exec()

    def mostrarListaImagenesReporteAnexos(main, idproyecto, tiporeporte):
        Reporte._armarDialogoImagenes(main, idproyecto, tiporeporte, por_componente=True)

    def mostrarListaImagenesReporteGeneral(main, idproyecto, tiporeporte):
        Reporte._armarDialogoImagenes(main, idproyecto, tiporeporte, por_componente=False)

    def borrarImagenFila(id_imagen, fila_layout, scroll_layout, dialog=None):
        respuesta = QMessageBox.question(
            dialog, "Borrar imagen", "¿Desea borrar esta imagen del reporte?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if respuesta != QMessageBox.Yes:
            return
        try:
            eliminado = ReporteController.ctrlEliminarGraficaReporte(id_imagen)
        except Exception as e:
            traceback.print_exc()
            mostrar_mensaje("Error", f"No se pudo borrar la imagen: {e}", "error")
            return
        if eliminado is False:
            mostrar_mensaje("Error", "No se pudo borrar la imagen.", "error")
            return
        # Quitar la fila de la pantalla solo si se borró
        Reporte._limpiarLayout(fila_layout)
        scroll_layout.removeItem(fila_layout)
        fila_layout.deleteLater()