import os
import traceback
from datetime import datetime
from PySide6.QtCore import QObject, QThread, Signal, QTimer, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel
from utils.shared.loading import LoadingView
from utils.common.alertas import mostrar_mensaje
from modules.empresa.softwareconfiguracion import SoftwareConfiguracion
from services.reportes.automatico.arbol_fantasma import ArbolFantasma
from services.reportes.automatico.proveedores import PROVEEDORES
from services.reportes.automatico.renderizador import renderizar
from services.reportes.automatico.constructor_pptx import construir_pptx
from services.reportes.automatico.catalogo_graficas import MODULOS, TIPOS


class _HiloDatos(QThread):
    progreso = Signal(int, int)
    terminado = Signal(list)

    def __init__(self, trabajos, cfg):
        super().__init__()
        self.trabajos, self.cfg = trabajos, cfg

    def run(self):
        resultados = []
        for i, (p, lista) in enumerate(self.trabajos):
            self.progreso.emit(i + 1, len(self.trabajos))
            try:
                k = PROVEEDORES[p["modulo"]][0](p, lista, self.cfg)
                resultados.append((k, None if k else "sin datos en el rango"))
            except Exception as e:
                traceback.print_exc()
                resultados.append((None, f"error: {e}"))
        self.terminado.emit(resultados)


class ReporteAutomaticoService(QObject):
    def __init__(self, main, idproyecto, nombreproyecto, arbol=None):
        super().__init__(main)
        self.main, self.idproyecto, self.nombreproyecto = main, idproyecto, nombreproyecto
        self.arbol = arbol or ArbolFantasma(idproyecto, nombreproyecto)

    # ── 1) preparar (hilo principal) ──
    def generar(self, pedidos):
        self._cfg = SoftwareConfiguracion.obtenerDataSoftware()
        self._trabajos, self._omitidos, self._slides = [], [], []
        for p in pedidos:
            p = dict(p)
            p["id_proyecto"] = self.idproyecto
            lista, nombre = self.arbol.lista_para(p)
            if not lista:
                self._omitidos.append(f"{p.get('nombre_componente', p['id_componente'])} – {p['modulo']}: sin equipos")
                continue
            p["nombre_componente"] = nombre
            self._trabajos.append((p, lista))
        if not self._trabajos:
            mostrar_mensaje("Informe Automático", "No hay equipos para generar el informe.", "advertencia")
            return

        self._loading = LoadingView.mostrarLoading()
        self._label = QLabel("Obteniendo datos...")
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setStyleSheet("color:white;font-weight:bold;padding:4px;"
                                  "background-color:rgba(0,0,0,170);border-radius:4px;")
        self._loading.layout().addWidget(self._label)
        self._loading.setWindowModality(Qt.ApplicationModal)
        self._loading.show()

        # ── 2) datos (hilo de trabajo) ──
        self._hilo = _HiloDatos(self._trabajos, self._cfg)
        self._hilo.progreso.connect(lambda i, n: self._label.setText(f"Obteniendo datos {i} de {n}..."))
        self._hilo.terminado.connect(self._datos_listos)
        self._hilo.start()

    # ── 3) dibujar de a una gráfica (hilo principal) ──
    def _datos_listos(self, resultados):
        self._resultados, self._i = resultados, 0
        QTimer.singleShot(0, self._siguiente)

    def _siguiente(self):
        if self._i >= len(self._trabajos):
            return self._finalizar()
        p, _ = self._trabajos[self._i]
        k, motivo = self._resultados[self._i]
        etiqueta = f"{p['nombre_componente']} – {MODULOS[p['modulo']]} {p['tipo']}"
        self._label.setText(f"Dibujando gráfica {self._i + 1} de {len(self._trabajos)}...")
        QApplication.processEvents()
        if k is None:
            self._omitidos.append(f"{etiqueta}: {motivo}")
        else:
            try:
                png = renderizar(p, k, self._cfg)
                self._slides.append({
                    "png": png,
                    "encabezado": f"{p['nombre_componente']}  ·  {TIPOS[p['modulo']][p['tipo']]}",
                    "periodo": f"{k['fi'][:10]} a {k['ff'][:10]}",
                })
            except Exception as e:
                traceback.print_exc()
                self._omitidos.append(f"{etiqueta}: error al dibujar ({e})")
        self._i += 1
        QTimer.singleShot(0, self._siguiente)

    # ── 4) PPTX + diálogo de guardado ──
    def _finalizar(self):
        self._label.setText("Armando presentación...")
        QApplication.processEvents()
        try:
            if not self._slides:
                self._loading.close()
                mostrar_mensaje("Informe Automático",
                                "No se generó ninguna gráfica.\n" + "\n".join(self._omitidos), "advertencia")
                return
            prs = construir_pptx(self._slides, self.nombreproyecto)
        finally:
            self._loading.close()

        sugerido = f"Informe_{self.nombreproyecto}_{datetime.now():%Y%m%d}.pptx".replace(" ", "_")
        carpeta = os.path.join(os.path.expanduser("~"), "Documents", sugerido)
        ruta, _ = QFileDialog.getSaveFileName(None, "Guardar informe", carpeta, "Presentación de PowerPoint (*.pptx)")
        if not ruta:
            return
        if not ruta.lower().endswith(".pptx"):
            ruta += ".pptx"
        try:
            prs.save(ruta)
        except PermissionError:
            mostrar_mensaje("Error", "No se pudo guardar: el archivo está abierto en otro programa.", "error")
            return
        msg = f"Informe guardado en:\n{ruta}"
        if self._omitidos:
            msg += "\n\nOmitidos:\n- " + "\n- ".join(self._omitidos)
        mostrar_mensaje("Informe Generado", msg, "informacion")