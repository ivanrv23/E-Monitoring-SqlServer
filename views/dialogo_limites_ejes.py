from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
                               QLabel, QDoubleSpinBox, QPushButton)


class DialogoLimitesEjes(QDialog):
    def __init__(self, parent=None, inferior=0.0, superior=0.0):
        super().__init__(parent)
        self.setWindowTitle("Configuración de Ejes")
        self.setModal(True)

        titulo = QLabel("Configurar Límites del Eje Y")
        fuente = titulo.font()
        fuente.setPointSize(12)
        titulo.setFont(fuente)
        titulo.setAlignment(Qt.AlignCenter)

        self.spin_inf = QDoubleSpinBox()
        self.spin_sup = QDoubleSpinBox()
        for spin, valor in ((self.spin_inf, inferior), (self.spin_sup, superior)):
            spin.setDecimals(3)
            spin.setRange(-1e9, 1e9)
            spin.setValue(valor)

        form = QFormLayout()
        form.addRow("Límite inferior (eje Y):", self.spin_inf)
        form.addRow("Límite superior (eje Y):", self.spin_sup)

        btn_reset = QPushButton("Restablecer Valores")
        btn_reset.clicked.connect(self._restablecer)
        btn_guardar = QPushButton("Guardar")
        btn_guardar.clicked.connect(self._guardar)
        btn_cancelar = QPushButton("Cancelar")
        btn_cancelar.clicked.connect(self.reject)

        fila = QHBoxLayout()
        fila.addWidget(btn_guardar)
        fila.addWidget(btn_cancelar)

        lay = QVBoxLayout(self)
        lay.addWidget(titulo)
        lay.addLayout(form)
        lay.addWidget(btn_reset)
        lay.addLayout(fila)

    def _restablecer(self):
        self.spin_inf.setValue(0.0)
        self.spin_sup.setValue(0.0)      # 0 / 0 = eje automático
        self.spin_inf.setStyleSheet("")

    def _guardar(self):
        if self.spin_sup.value() != 0 and self.spin_inf.value() >= self.spin_sup.value():
            self.spin_inf.setStyleSheet("border:1px solid red;")
            return
        self.accept()

    def valores(self):
        return self.spin_inf.value(), self.spin_sup.value()