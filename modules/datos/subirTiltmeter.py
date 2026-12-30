import qtawesome as qta
import shutil
import qtawesome as qta
from PySide6.QtWidgets import QLineEdit, QHBoxLayout
from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (QApplication, QDialog, QVBoxLayout, QPushButton, QComboBox,
                               QTableWidget, QTableWidgetItem, QLabel, QFileDialog, QInputDialog)
from controllers.TiltmeterController import TiltmeterController
from utils.common.alertas import mostrar_mensaje
from utils.common.rutasarchivos import resource_path
from controllers.ProyectoController import ProyectoController


class SubirTiltmeter:

    @staticmethod
    def cargarFormato(main, proyecto_id):
        dialogo = QDialog(main)
        dialogo.setWindowTitle("Data Tiltmeter")
        layout = QVBoxLayout(dialogo)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        combo = QComboBox()
        for fila_comp in ProyectoController.ctrlObtenerComponentesProyecto(proyecto_id) or []:
            combo.addItem(str(fila_comp[2]), fila_comp[0])

        boton_archivo = QPushButton()
        boton_archivo.setIcon(qta.icon("fa6s.file-arrow-up"))
        campo_ruta = QLineEdit()
        campo_ruta.setReadOnly(True)
        fila = QHBoxLayout()
        fila.addWidget(boton_archivo)
        fila.addWidget(campo_ruta)

        mensaje = QLabel("")
        mensaje.setWordWrap(True)
        boton_aceptar = QPushButton("ACEPTAR")

        layout.addWidget(combo)
        layout.addWidget(QLabel("Cargue archivos Excel:"))
        layout.addLayout(fila)
        layout.addWidget(mensaje)
        layout.addWidget(boton_aceptar, alignment=Qt.AlignRight)

        def avisar(texto, color):
            mensaje.setText(texto)
            mensaje.setStyleSheet(f"color: {color};")

        def elegir_archivo():
            ruta, _ = QFileDialog.getOpenFileName(dialogo, "Seleccionar Excel", "",
                                                  "Excel (*.xlsx *.xls)")
            if ruta:
                campo_ruta.setText(ruta)
                avisar("", "black")

        def aceptar():
            if combo.currentData() is None:
                avisar("Seleccione un componente.", "orange")
                return
            if not campo_ruta.text():
                avisar("Seleccione un archivo Excel.", "orange")
                return
            correcto, texto = TiltmeterController.ctrlImportarExcel(
                proyecto_id, combo.currentData(), campo_ruta.text())
            avisar(texto, "green" if correcto else "red")
            if correcto:
                campo_ruta.clear()

        boton_archivo.clicked.connect(elegir_archivo)
        boton_aceptar.clicked.connect(aceptar)
        dialogo.exec()

    @staticmethod
    def descargarFormato():
        origen = resource_path("resources/formatos/FormatoTiltmeter.xlsx")
        destino, _ = QFileDialog.getSaveFileName(None, "Guardar formato",
                                                 "FormatoTiltmeter.xlsx", "Excel (*.xlsx)")
        if not destino:
            return
        try:
            shutil.copy(origen, destino)
            mostrar_mensaje("Tiltmeter", "Formato descargado.", "informacion")
        except Exception as e:
            mostrar_mensaje("Tiltmeter", f"No se pudo descargar: {e}", "error")

    @staticmethod
    def registrarDataTiltmeter(main, proyecto_id, ruta_excel=None):
        ui = QUiLoader().load(resource_path("ui/datatiltmeter.ui"), None)
        dialogo = QDialog(main)
        dialogo.setWindowTitle("Data de Tiltmeter")
        dialogo.resize(ui.size())
        QVBoxLayout(dialogo).addWidget(ui)

        combo = dialogo.findChild(QComboBox, "combo_tiltmeter")
        tabla = dialogo.findChild(QTableWidget, "table_tiltmeter_data")
        mensaje = dialogo.findChild(QLabel, "label_mensaje_estado")
        mensaje.setText("")

        for componente, _, _, nombre, idequipo in TiltmeterController.ctrlListarEquipos(proyecto_id):
            combo.addItem(f"{nombre} - {componente}", idequipo)

        def avisar(texto, color):
            mensaje.setText(texto)
            mensaje.setStyleSheet(f"color: {color};")

        def pegar():
            texto = QApplication.clipboard().text()
            if not texto:
                return
            inicio_f = max(tabla.currentRow(), 0)
            inicio_c = max(tabla.currentColumn(), 0)
            for i, linea in enumerate(texto.rstrip("\r\n").split("\n")):
                f = inicio_f + i
                if f >= tabla.rowCount():
                    tabla.insertRow(f)
                for j, valor in enumerate(linea.rstrip("\r").split("\t")):
                    if inicio_c + j < tabla.columnCount():
                        tabla.setItem(f, inicio_c + j, QTableWidgetItem(valor.strip()))

        def celda(f, c):
            item = tabla.item(f, c)
            return item.text().strip() if item else ""

        def numero(texto):
            return float(texto.replace(",", "."))

        def fecha_hora(texto):
            for formato in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
                            "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    return datetime.strptime(texto, formato).strftime("%Y-%m-%d %H:%M:%S")
                except ValueError:
                    pass
            raise ValueError("Fecha u hora no válida")

        def guardar():
            if combo.currentData() is None:
                avisar("Seleccione un tiltmeter.", "orange")
                return
            filas = []
            for f in range(tabla.rowCount()):
                if not any(celda(f, c) for c in range(5)):
                    continue
                try:
                    temp = numero(celda(f, 4)) if celda(f, 4) else None
                    filas.append((fecha_hora(f"{celda(f, 0)} {celda(f, 1)}".strip()),
                                  numero(celda(f, 2)), numero(celda(f, 3)), temp))
                except ValueError:
                    avisar(f"Revise los datos de la fila {f + 1}.", "red")
                    return
            if not filas:
                avisar("No hay datos para guardar.", "orange")
                return
            nuevas = TiltmeterController.ctrlGuardarLecturas(proyecto_id, combo.currentData(), filas)
            if nuevas is None:
                avisar("Error al guardar los datos.", "red")
            else:
                avisar(f"Lecturas nuevas guardadas: {nuevas}", "green")
                tabla.setRowCount(0)
                tabla.setRowCount(1)

        if tabla.rowCount() == 0:
            tabla.setRowCount(1)
        atajo = QShortcut(QKeySequence.Paste, tabla)
        atajo.setContext(Qt.WidgetWithChildrenShortcut)
        atajo.activated.connect(pegar)

        dialogo.findChild(QPushButton, "btn_guardar").clicked.connect(guardar)
        dialogo.findChild(QPushButton, "btn_cancelar").clicked.connect(dialogo.reject)
        dialogo.exec()