from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QPushButton, QLabel, QLineEdit, QTextEdit, QComboBox, QSpinBox,
                               QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView,
                               QFileDialog, QMessageBox, QDialog)

from utils.generic.cargariconos import cargarIcono
from utils.generic.listaiconos import ListaIconos
from views.dialogo_limites_ejes import DialogoLimitesEjes
from services.reportes.automatico.catalogo_graficas import MODULOS, TIPOS, unidades_para


# Equipos de ejemplo por módulo. En producción pasa los reales a cargar_equipos().
PREFIJOS = {
    "DESPLAZAMIENTO": "PR", "VELOCIDAD": "PR", "ANALISIS": "PR",
    "PIEZOMETROS": "PZ", "CELDAS": "CE", "ACELEROGRAFOS": "AC",
    "INCLINOMETROS": "IN", "TDR": "TDR",
}

EQUIPOS_EJEMPLO = {
    clave: [f"{PREFIJOS.get(clave, clave[:2])}-01", f"{PREFIJOS.get(clave, clave[:2])}-02"]
    for clave in MODULOS
}

UNIDADES_POR_MODULO = {
    "DESPLAZAMIENTO": ["m", "cm", "mm"],
    "VELOCIDAD": ["m/día", "cm/día", "mm/día", "m/hora", "cm/hora", "mm/hora"],
    "ANALISIS": ["d/m", "d/cm", "d/mm", "h/m", "h/cm", "h/mm"],
    "INCLINOMETROS": ["mm", "cm", "m"],            # AJUSTAR
    "PIEZOMETROS": ["m", "msnm", "kPa"],           # AJUSTAR
    "CELDAS": ["mm", "cm", "m"],                   # AJUSTAR
    "ACELEROGRAFOS": ["g", "m/s²", "cm/s²"],       # AJUSTAR
    "TDR": ["mm", "cm", "m"],                      # AJUSTAR
}

SECCIONES = ("tablas", "anexos")

ORDEN_ROL = Qt.UserRole + 2     # orden en que se marcó
FILA_ROL = Qt.UserRole + 3      # posición original
TIPO_ROL = Qt.UserRole + 4      # cálculo propio de cada fila

CAMPOS = {
    "encabezado": (QLineEdit, "input_encabezado_2"),
    "pie": (QLineEdit, "input_pie_pagina_2"),
    "titulo": (QLineEdit, "input_titulo_2"),
    "asunto": (QLineEdit, "input_asunto_2"),
    "descripcion": (QTextEdit, "input_descripcion_2"),
}


def texto_rango(rango):
    return "todo el período" if not rango else f"últimos {rango} días"


def texto_ejes(ejes):
    if not ejes or ejes[1] == 0:
        return "Auto"
    return f"{ejes[0]:g} a {ejes[1]:g}"


class HistorialView:

    @staticmethod
    def _tipos(clave, seccion):
        tipos = dict(TIPOS.get(clave, {}))
        if clave == "INCLINOMETROS" and seccion == "anexos":
            nombres = {n.lower() for n in tipos.values()}
            for tipo, nombre in (("MAPA", "Mapa de Calor"), ("SEGMENTO", "Velocidad por Segmento")):
                if nombre.lower() not in nombres:
                    tipos[tipo] = nombre
        return tipos

    def __init__(self, main):
        self.main = main
        self.ruta_logo = None
        self.idproyecto = None
        self.ejes = {}          # {instrumento: (inf, sup)}
        self._contador = 0
        
        self.campos = {}
        for k, (c, n) in CAMPOS.items():
            w = self.main.findChild(c, n)
            if w is None:
                print(f"[Historial] campo opcional no encontrado: {n}")
            else:
                self.campos[k] = w
        self.iniciales = {k: self._texto(w) for k, w in self.campos.items()}
        self.input_logo = self._buscar(QLineEdit, "input_imagen_2")
        self.lb_logo = self._buscar(QLabel, "lb_logo_hist_2")

        boton_logo = self._buscar(QPushButton, "btn_imagen_reportegeneral_2")
        cargarIcono(boton_logo, ListaIconos.ICONOS["subirimagen"])
        boton_logo.setIconSize(QSize(20, 20))
        boton_logo.setEnabled(True)
        boton_logo.clicked.connect(self.cargar_logo)

        self.secciones = {}
        for s in SECCIONES:
            sufijo = "tablas_hist_2" if s == "tablas" else "anexos_hist_2"
            tabla_nombre = ("table_tablas_resumen_hist_2" if s == "tablas"
                            else "table_anexos_graficas_hist_2")
            w = {
                "instrumento": self._buscar(QComboBox, f"combo_instrumento_{sufijo}"),
                "calculo": self._buscar(QComboBox, f"combo_calculo_{sufijo}"),
                "unidad": self._buscar(QComboBox, f"combo_unidades_{sufijo}"),
                "rango": self._buscar(QSpinBox, f"spin_rango_{sufijo}"),
                "tabla": self._buscar(QTableWidget, tabla_nombre),
            }
            self._llenar_instrumentos(w["instrumento"])
            w["rango"].setRange(0, 10000)
            w["rango"].setSuffix(" días")
            w["rango"].setSpecialValueText("Todo")   # 0 = todo el período
            w["rango"].setValue(30)
            w["instrumento"].currentIndexChanged.connect(
                lambda _i, sec=s: self._al_cambiar_instrumento(sec))
            w["calculo"].currentIndexChanged.connect(
                lambda _i, sec=s: self._al_cambiar_calculo(sec))
            self.secciones[s] = w
            w["tabla"].itemChanged.connect(self._al_cambiar_check)
            self._al_cambiar_instrumento(s)

            self._buscar(QPushButton, f"btn_aplicar_todos_{sufijo}").clicked.connect(
                lambda *_, sec=s: self.aplicar(sec))

        self._buscar(QPushButton, "btn_ejes_anexos_hist_2").clicked.connect(self.abrir_ejes)

    def _buscar(self, clase, nombre):
        widget = self.main.findChild(clase, nombre)
        if widget is None:
            raise RuntimeError(f"No se encontró {clase.__name__} '{nombre}'")
        return widget

    @staticmethod
    def _texto(w):
        return w.toPlainText() if isinstance(w, QTextEdit) else w.text()

    def leer(self):
        return {k: self._texto(w) for k, w in self.campos.items()}

    # ── logo ──
    def poner_logo(self, ruta):
        imagen = QPixmap(ruta) if ruta else QPixmap()
        self.ruta_logo = ruta if not imagen.isNull() else None
        self.input_logo.setText(self.ruta_logo or "")
        if not imagen.isNull():
            imagen = imagen.scaled(self.lb_logo.size(), Qt.KeepAspectRatio,
                                   Qt.SmoothTransformation)
        self.lb_logo.setPixmap(imagen)

    def cargar_logo(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self.main, "Seleccionar logo", "", "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif)")
        if ruta:
            self.poner_logo(ruta)

    # ── controles ──
    @staticmethod
    def _llenar_instrumentos(combo):
        combo.clear()
        combo.addItem("— Seleccione —", None)
        for clave, nombre in MODULOS.items():
            combo.addItem(nombre, clave)

    def _al_cambiar_instrumento(self, seccion):
        w = self.secciones[seccion]
        clave = w["instrumento"].currentData()
        w["calculo"].blockSignals(True)
        w["calculo"].clear()
        if clave:
            for tipo, nombre in self._tipos(clave, seccion).items():
                w["calculo"].addItem(nombre, tipo)
        w["calculo"].blockSignals(False)
        self._al_cambiar_calculo(seccion)
        self._filtrar_tabla(seccion)

    def _al_cambiar_calculo(self, seccion):
        w = self.secciones[seccion]
        clave = w["instrumento"].currentData()
        tipo = w["calculo"].currentData()
        w["unidad"].clear()
        if tipo in ("MAPA", "SEGMENTO"):
            w["unidad"].addItem("mm", 1000)
        elif clave and tipo:
            for nombre, valor in unidades_para(clave, tipo):
                w["unidad"].addItem(nombre, valor)


    def _filtrar_tabla(self, seccion):
        w = self.secciones[seccion]
        clave = w["instrumento"].currentData()
        tabla = w["tabla"]
        for f in range(tabla.rowCount()):
            configurada = tabla.item(f, 0).data(Qt.UserRole) is not None
            del_instrumento = (clave is not None
                               and tabla.item(f, 1).data(Qt.UserRole) == clave)
            # se muestran los equipos ya guardados y los del instrumento elegido
            tabla.setRowHidden(f, not (configurada or del_instrumento))

    def _marcar_orden(self, item, orden=None):
        if orden is None:
            self._contador += 1
            orden = self._contador
        else:
            self._contador = max(self._contador, orden)
        item.setData(ORDEN_ROL, orden)

    def _al_cambiar_check(self, item):
        if item.column() != 0:
            return
        tabla = item.tableWidget()
        tabla.blockSignals(True)
        try:
            if item.checkState() == Qt.Checked:
                if item.data(ORDEN_ROL) is None:
                    self._marcar_orden(item)
            else:
                item.setData(ORDEN_ROL, None)
                if item.data(Qt.UserRole) is not None:
                    item.setData(Qt.UserRole, None)
                    for c in range(3, tabla.columnCount()):
                        tabla.item(item.row(), c).setText("")
        finally:
            tabla.blockSignals(False)

    def ordenar(self, seccion):
        """Configurados arriba, en orden de selección; el resto como estaba."""
        tabla = self.secciones[seccion]["tabla"]
        tabla.blockSignals(True)
        filas = [[tabla.takeItem(f, c) for c in range(tabla.columnCount())]
                 for f in range(tabla.rowCount())]

        def clave(fila):
            item = fila[0]
            if item.data(Qt.UserRole) is not None:
                return (0, item.data(ORDEN_ROL))
            return (1, item.data(FILA_ROL))

        for f, fila in enumerate(sorted(filas, key=clave)):
            for c, item in enumerate(fila):
                tabla.setItem(f, c, item)
        tabla.blockSignals(False)
        self._filtrar_tabla(seccion)

    def abrir_ejes(self):
        clave = self.secciones["anexos"]["instrumento"].currentData()
        if not clave:
            QMessageBox.warning(self.main, "Ejes", "Seleccione primero un instrumento.")
            return
        inf, sup = self.ejes.get(clave, (0.0, 0.0))
        dlg = DialogoLimitesEjes(self.main, inf, sup)
        if dlg.exec() == QDialog.Accepted:
            self.ejes[clave] = dlg.valores()

    # ── tablas ──
    COLUMNAS = {
        "tablas": ["Equipo", "Instrumento", "Cálculo", "Unidad", "Rango"],
        "anexos": ["Equipo", "Instrumento", "Cálculo", "Unidad", "Rango", "Eje Y"],
    }

    def cargar_equipos(self, equipos):
        """equipos = {clave_modulo: [nombres]}"""
        self._contador = 0
        base = [(clave, n[0], n[1]) if isinstance(n, tuple) else (clave, n, None)
                for clave, nombres in equipos.items() for n in nombres]
        for seccion, w in self.secciones.items():
            filas = [(clave, nombre, idc, tipo, calculo)
                    for clave, nombre, idc in base
                    for tipo, calculo in self._tipos(clave, seccion).items()]
            tabla = w["tabla"]
            cols = self.COLUMNAS[seccion]
            tabla.blockSignals(True)
            tabla.clear()
            tabla.setColumnCount(len(cols))
            tabla.setHorizontalHeaderLabels(cols)
            tabla.setRowCount(len(filas))
            tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
            tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            tabla.horizontalHeader().setStretchLastSection(True)
            for fila, (clave, nombre, idc, tipo, calculo) in enumerate(filas):
                item = QTableWidgetItem(nombre)
                item.setData(FILA_ROL, fila)
                item.setData(Qt.UserRole + 1, idc)
                item.setData(TIPO_ROL, tipo)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Unchecked)
                tabla.setItem(fila, 0, item)
                inst = QTableWidgetItem(MODULOS.get(clave, clave))
                inst.setData(Qt.UserRole, clave)
                tabla.setItem(fila, 1, inst)
                tabla.setItem(fila, 2, QTableWidgetItem(calculo))
                for c in range(3, len(cols)):
                    tabla.setItem(fila, c, QTableWidgetItem(""))
            tabla.blockSignals(False)
            self._filtrar_tabla(seccion)

    def aplicar(self, seccion):
        w = self.secciones[seccion]
        clave = w["instrumento"].currentData()
        if not clave:
            QMessageBox.warning(self.main, "Instrumento", "Seleccione un instrumento.")
            return
        tabla = w["tabla"]
        marcadas = [f for f in range(tabla.rowCount())
                    if not tabla.isRowHidden(f)
                    and tabla.item(f, 0).checkState() == Qt.Checked
                    and tabla.item(f, 0).data(Qt.UserRole) is None]
        if not marcadas:
            QMessageBox.warning(self.main, "Equipos", "Marque al menos una fila sin configurar.")
            return
        for fila in marcadas:
            tipo = tabla.item(fila, 0).data(TIPO_ROL)
            if tipo in ("MAPA", "SEGMENTO"):
                unidades = [("mm", 1000)]
            else:
                unidades = list(unidades_para(clave, tipo)) or [("No aplica", 1)]
            # la unidad elegida si sirve para este cálculo; si no, la primera válida
            unidad = next((u for u in unidades if u[0] == w["unidad"].currentText()), unidades[0])
            self.asignar(seccion, fila, {
                "instrumento": clave,
                "calculo": tipo,
                "calculo_nombre": tabla.item(fila, 2).text(),
                "unidad": unidad[0],
                "unidad_valor": unidad[1],
                "rango": w["rango"].value(),
                "ejes": list(self.ejes.get(clave, (0.0, 0.0))) if seccion == "anexos" else None,
            })
        self.ordenar(seccion)

    def asignar(self, seccion, fila, config):
        tabla = self.secciones[seccion]["tabla"]
        tabla.blockSignals(True)        # evita que _al_cambiar_check borre la config
        try:
            item = tabla.item(fila, 0)
            self._marcar_orden(item, config.get("orden") or item.data(ORDEN_ROL))
            config["orden"] = item.data(ORDEN_ROL)
            item.setData(Qt.UserRole, config)
            tabla.item(fila, 0).setCheckState(Qt.Checked)
            tabla.item(fila, 2).setText(config["calculo_nombre"])
            tabla.item(fila, 3).setText(config["unidad"])
            tabla.item(fila, 4).setText(texto_rango(config["rango"]))
            if seccion == "anexos":
                tabla.item(fila, 5).setText(texto_ejes(config.get("ejes")))
        finally:
            tabla.blockSignals(False)
        self._filtrar_tabla(seccion)
            
    def configuraciones(self):
        resultado = []
        for seccion, w in self.secciones.items():
            tabla = w["tabla"]
            filas = []
            for f in range(tabla.rowCount()):
                item = tabla.item(f, 0)
                config = item.data(Qt.UserRole)
                if config and item.checkState() == Qt.Checked:
                    filas.append({"seccion": seccion, "grupo": tabla.item(f, 1).text(),
                                  "equipo": item.text(),
                                  "id_componente": item.data(Qt.UserRole + 1), **config})
            resultado += sorted(filas, key=lambda r: r["orden"])
        return resultado