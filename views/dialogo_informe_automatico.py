import os
import re
from controllers.ReporteController import ReporteController

from PySide6.QtCore import Qt, QDate, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QListWidget,
                               QListWidgetItem, QPushButton, QCheckBox, QLabel, QDateEdit,
                               QDialogButtonBox, QTreeWidget, QTreeWidgetItem)
from services.reportes.automatico.catalogo_graficas import (
    MODULOS, TIPOS, unidades_filtradas, tiempos_para, unidad_por_defecto)
from services.reportes.automatico.arbol_fantasma import ArbolFantasma
from services.reportes.automatico import historial


class DialogoInformeAutomatico(QDialog):
    def __init__(self, idproyecto, nombreproyecto, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Informe Automático")
        self.resize(560, 700)
        self.arbol = ArbolFantasma(idproyecto, nombreproyecto)

        self.cb_modulo, self.cb_tipo = QComboBox(), QComboBox()
        self.cb_unidad, self.cb_tiempo = QComboBox(), QComboBox()
        for clave, nombre in MODULOS.items():
            self.cb_modulo.addItem(nombre, clave)

        self.lista_comp = QTreeWidget()
        self.lista_comp.setHeaderHidden(True)
        self.lista_comp.itemChanged.connect(lambda *_: self._actualizar_unidades())
        self.chk_umbral = QCheckBox("Incluir umbrales"); self.chk_umbral.setChecked(True)
        self.chk_pluvio = QCheckBox("Incluir pluviómetro (si el componente tiene)"); self.chk_pluvio.setChecked(True)
        self.chk_rango = QCheckBox("Rango manual (si no, último mes de datos)")
        self.d_ini, self.d_fin = QDateEdit(QDate.currentDate().addMonths(-1)), QDateEdit(QDate.currentDate())
        for d in (self.d_ini, self.d_fin):
            d.setCalendarPopup(True); d.setDisplayFormat("dd/MM/yyyy"); d.setEnabled(False)
        self.chk_rango.toggled.connect(lambda c: (self.d_ini.setEnabled(c), self.d_fin.setEnabled(c)))

        self.btn_agregar = QPushButton("Agregar a la lista  ▼")
        self.lista_pedidos = QListWidget()
        # gráficas ya creadas
        for titulo, ruta in historial.listar(idproyecto):
            item = QListWidgetItem(titulo)
            item.setData(Qt.UserRole + 1, ruta)
            self.lista_pedidos.addItem(item)
        self.lista_pedidos.itemDoubleClicked.connect(self._abrir_imagen)

        self.cb_destino = QComboBox()
        for texto, clave in (("Reporte General", "GENERAL"), ("Anexo 1", "ANEXO1"), ("Anexo 2", "ANEXO2")):
            self.cb_destino.addItem(texto, clave)
        btn_quitar = QPushButton("Quitar seleccionado")
        btn_quitar.clicked.connect(self._quitar)
        self.btn_agregar.clicked.connect(self._agregar)

        form = QFormLayout()
        form.addRow("Módulo:", self.cb_modulo); form.addRow("Gráfica:", self.cb_tipo)
        form.addRow("Unidad:", self.cb_unidad); form.addRow("Eje X:", self.cb_tiempo)
        fechas = QHBoxLayout(); fechas.addWidget(self.d_ini); fechas.addWidget(QLabel("a")); fechas.addWidget(self.d_fin)

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.button(QDialogButtonBox.Ok).setText("Aplicar")
        botones.button(QDialogButtonBox.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept); botones.rejected.connect(self.reject)   
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel("Componentes:")); lay.addWidget(self.lista_comp)
        lay.addWidget(self.chk_umbral); lay.addWidget(self.chk_pluvio)
        lay.addWidget(self.chk_rango); lay.addLayout(fechas)
        lay.addWidget(self.btn_agregar)
        lay.addWidget(QLabel("Gráficas del informe:")); lay.addWidget(self.lista_pedidos)
        lay.addWidget(btn_quitar)
        lay.addWidget(QLabel("Agregar las gráficas a:")); lay.addWidget(self.cb_destino)
        lay.addWidget(botones)

        self.cb_modulo.currentIndexChanged.connect(self._cambio_modulo)
        self.cb_tipo.currentIndexChanged.connect(self._cambio_tipo)
        self._cambio_modulo()

    def _cambio_modulo(self):
        modulo = self.cb_modulo.currentData()
        self.cb_tipo.blockSignals(True); self.lista_comp.blockSignals(True)
        self.cb_tipo.clear(); self.lista_comp.clear()
        for clave, texto in TIPOS[modulo].items():
            self.cb_tipo.addItem(texto, clave)
        self.cb_tipo.blockSignals(False)
        for idc, nombre, equipos in self.arbol.listar_componentes(modulo):
            top = QTreeWidgetItem(self.lista_comp, [nombre])
            top.setData(0, Qt.UserRole, idc)
            flags = top.flags() | Qt.ItemIsUserCheckable
            if equipos:
                flags |= Qt.ItemIsAutoTristate
            top.setFlags(flags)
            top.setCheckState(0, Qt.Unchecked)
            for equipo, tipo_eq in equipos:
                hijo = QTreeWidgetItem(top, [equipo])
                hijo.setData(0, Qt.UserRole, f"{idc}|{equipo}")
                hijo.setData(0, Qt.UserRole + 1, tipo_eq)
                hijo.setFlags(hijo.flags() | Qt.ItemIsUserCheckable)
                hijo.setCheckState(0, Qt.Unchecked)
            top.setExpanded(bool(equipos))
        self.lista_comp.blockSignals(False)
        self._cambio_tipo()

    def _tipos_equipo_marcados(self):
        tipos = set()
        for i in range(self.lista_comp.topLevelItemCount()):
            top = self.lista_comp.topLevelItem(i)
            for k in range(top.childCount()):
                hijo = top.child(k)
                if hijo.checkState(0) == Qt.Checked:
                    tipos.add(hijo.data(0, Qt.UserRole + 1))
        return tipos

    def _actualizar_unidades(self):
        modulo, tipo = self.cb_modulo.currentData(), self.cb_tipo.currentData()
        if modulo is None or tipo is None:
            return
        actual = self.cb_unidad.currentData()
        self.cb_unidad.blockSignals(True)
        self.cb_unidad.clear()
        opciones = unidades_filtradas(modulo, tipo, self._tipos_equipo_marcados())
        for texto, clave in opciones:
            self.cb_unidad.addItem(texto, clave)
        idx = self.cb_unidad.findData(actual)
        if idx < 0:
            idx = self.cb_unidad.findData(unidad_por_defecto(modulo, tipo))
        self.cb_unidad.setCurrentIndex(max(idx, 0))
        self.cb_unidad.blockSignals(False)
        self.cb_unidad.setEnabled(self.cb_unidad.count() > 1)

    def _cambio_tipo(self):
        modulo, tipo = self.cb_modulo.currentData(), self.cb_tipo.currentData()
        self.cb_tiempo.clear()
        tiempos = tiempos_para(modulo, tipo)
        for texto, clave in tiempos:
            self.cb_tiempo.addItem(texto, clave)
        es_serie = any(c == "FECHA" for _, c in tiempos)
        admite_rango = es_serie or modulo in ("INCLINOMETROS", "TDR")
        self.chk_pluvio.setEnabled(es_serie and modulo != "ANALISIS")
        self.chk_rango.setEnabled(admite_rango)
        for d in (self.d_ini, self.d_fin):
            d.setEnabled(admite_rango and self.chk_rango.isChecked())
        self._actualizar_unidades()

    def _nuevo_pedido(self, idc, nombre):
        modulo = self.cb_modulo.currentData()
        pedido = {
            "modulo": modulo, "tipo": self.cb_tipo.currentData(),
            "id_componente": idc, "nombre_componente": nombre,
            "unidad": self.cb_unidad.currentData(), "tiempo": self.cb_tiempo.currentData(),
            "umbrales": self.chk_umbral.isChecked(),
            "pluviometro": self.chk_pluvio.isEnabled() and self.chk_pluvio.isChecked(),
        }
        if self.chk_rango.isEnabled() and self.chk_rango.isChecked():
            pedido["fecha_inicio"] = self.d_ini.date().toString("yyyy-MM-dd") + " 00:00:00"
            pedido["fecha_fin"] = self.d_fin.date().toString("yyyy-MM-dd") + " 23:59:59"
        lw = QListWidgetItem(f"{self.cb_modulo.currentText()} · {self.cb_tipo.currentText()} · {nombre}")
        lw.setData(Qt.UserRole, pedido)
        self.lista_pedidos.addItem(lw)

    def _agregar(self):
        for i in range(self.lista_comp.topLevelItemCount()):
            top = self.lista_comp.topLevelItem(i)
            if top.childCount() == 0:
                if top.checkState(0) == Qt.Checked:
                    self._nuevo_pedido(top.data(0, Qt.UserRole), top.text(0))
                continue
            for k in range(top.childCount()):
                hijo = top.child(k)
                if hijo.checkState(0) == Qt.Checked:
                    self._nuevo_pedido(hijo.data(0, Qt.UserRole), f"{top.text(0)} – {hijo.text(0)}")

    def _abrir_imagen(self, item):
        ruta = item.data(Qt.UserRole + 1)
        if ruta:
            QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))

    def _borrar_del_reporte(self, etiqueta):
        _, tipo, nombre = etiqueta.split(" · ", 2)
        limpiar = lambda t: re.sub(r'[\\/:*?"<>|]', "-", t)
        buscado = limpiar(f"{tipo} - {nombre}")
        borradas = 0
        for comp in ReporteController.ctrlObtenerComponentes(self.arbol.idproyecto) or []:
            for destino in ("GENERAL", "ANEXO1", "ANEXO2"):
                for fila in ReporteController.ctrlListarImagenesReportes(comp[0], destino) or []:
                    titulo = fila[5] if len(fila) > 5 and isinstance(fila[5], str) else ""
                    desc = fila[6] if len(fila) > 6 and isinstance(fila[6], str) else ""
                    if desc.startswith("Período:") and limpiar(titulo) == buscado:
                        if ReporteController.ctrlEliminarGraficaReporte(fila[0]) is not False:
                            borradas += 1
        print(f"QUITAR: {buscado!r} -> {borradas} borradas de la base")
        return borradas

    def _quitar(self):
        for item in self.lista_pedidos.selectedItems():
            ruta = item.data(Qt.UserRole + 1)
            if ruta:  # gráfica ya creada
                try:
                    borradas = self._borrar_del_reporte(item.text())
                    if borradas == 0:
                        print("Ya no estaba en la base; se limpia solo el archivo y la lista.")
                except Exception as e:
                    # error real de la base: no se toca nada
                    print(f"Error al quitar la gráfica: {e}")
                    continue
                if os.path.isfile(ruta):
                    try:
                        os.remove(ruta)
                    except OSError as e:
                        print(f"No se pudo borrar el archivo: {e}")
            self.lista_pedidos.takeItem(self.lista_pedidos.row(item))
            
    def pedidos(self):
        datos = (self.lista_pedidos.item(i).data(Qt.UserRole) for i in range(self.lista_pedidos.count()))
        return [d for d in datos if d]  # omite las gráficas ya creadas

    def destino(self):
        return self.cb_destino.currentData()