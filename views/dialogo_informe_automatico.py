from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QListWidget,
                               QListWidgetItem, QPushButton, QCheckBox, QLabel, QDateEdit, QDialogButtonBox)
from services.reportes.automatico.catalogo_graficas import (
    MODULOS, TIPOS, TIEMPOS, unidades_para)
from services.reportes.automatico.arbol_fantasma import ArbolFantasma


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
        for texto, clave in TIEMPOS:
            self.cb_tiempo.addItem(texto, clave)

        self.lista_comp = QListWidget()
        self.chk_umbral = QCheckBox("Incluir umbrales"); self.chk_umbral.setChecked(True)
        self.chk_pluvio = QCheckBox("Incluir pluviómetro (si el componente tiene)"); self.chk_pluvio.setChecked(True)
        self.chk_rango = QCheckBox("Rango manual (si no, último mes de datos)")
        self.d_ini, self.d_fin = QDateEdit(QDate.currentDate().addMonths(-1)), QDateEdit(QDate.currentDate())
        for d in (self.d_ini, self.d_fin):
            d.setCalendarPopup(True); d.setDisplayFormat("dd/MM/yyyy"); d.setEnabled(False)
        self.chk_rango.toggled.connect(lambda c: (self.d_ini.setEnabled(c), self.d_fin.setEnabled(c)))

        self.btn_agregar = QPushButton("Agregar a la lista  ▼")
        self.lista_pedidos = QListWidget()
        btn_quitar = QPushButton("Quitar seleccionado")
        btn_quitar.clicked.connect(lambda: [self.lista_pedidos.takeItem(self.lista_pedidos.row(i))
                                            for i in self.lista_pedidos.selectedItems()])
        self.btn_agregar.clicked.connect(self._agregar)

        form = QFormLayout()
        form.addRow("Módulo:", self.cb_modulo); form.addRow("Gráfica:", self.cb_tipo)
        form.addRow("Unidad:", self.cb_unidad); form.addRow("Eje X:", self.cb_tiempo)
        fechas = QHBoxLayout(); fechas.addWidget(self.d_ini); fechas.addWidget(QLabel("a")); fechas.addWidget(self.d_fin)

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.button(QDialogButtonBox.Ok).setText("Generar")
        botones.accepted.connect(self.accept); botones.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel("Componentes:")); lay.addWidget(self.lista_comp)
        lay.addWidget(self.chk_umbral); lay.addWidget(self.chk_pluvio)
        lay.addWidget(self.chk_rango); lay.addLayout(fechas)
        lay.addWidget(self.btn_agregar)
        lay.addWidget(QLabel("Gráficas del informe:")); lay.addWidget(self.lista_pedidos)
        lay.addWidget(btn_quitar); lay.addWidget(botones)

        self.cb_modulo.currentIndexChanged.connect(self._cambio_modulo)
        self._cambio_modulo()

    def _cambio_modulo(self):
        modulo = self.cb_modulo.currentData()
        self.cb_tipo.clear(); self.cb_unidad.clear(); self.lista_comp.clear()
        for clave, texto in TIPOS[modulo].items():
            self.cb_tipo.addItem(texto, clave)
        for texto, clave in unidades_para(modulo):
            self.cb_unidad.addItem(texto, clave)
        for idc, nombre in self.arbol.listar_componentes(modulo):
            it = QListWidgetItem(nombre)
            it.setData(Qt.UserRole, idc)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.lista_comp.addItem(it)

    def _agregar(self):
        modulo = self.cb_modulo.currentData()
        for i in range(self.lista_comp.count()):
            it = self.lista_comp.item(i)
            if it.checkState() != Qt.Checked:
                continue
            pedido = {
                "modulo": modulo, "tipo": self.cb_tipo.currentData(),
                "id_componente": it.data(Qt.UserRole), "nombre_componente": it.text(),
                "unidad": self.cb_unidad.currentData(), "tiempo": self.cb_tiempo.currentData(),
                "umbrales": self.chk_umbral.isChecked(), "pluviometro": self.chk_pluvio.isChecked(),
            }
            if self.chk_rango.isChecked():
                pedido["fecha_inicio"] = self.d_ini.date().toString("yyyy-MM-dd") + " 00:00:00"
                pedido["fecha_fin"] = self.d_fin.date().toString("yyyy-MM-dd") + " 23:59:59"
            lw = QListWidgetItem(f"{self.cb_modulo.currentText()} · {self.cb_tipo.currentText()} · {it.text()}")
            lw.setData(Qt.UserRole, pedido)
            self.lista_pedidos.addItem(lw)

    def pedidos(self):
        return [self.lista_pedidos.item(i).data(Qt.UserRole) for i in range(self.lista_pedidos.count())]