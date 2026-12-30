import os
import traceback
import io
from PIL import Image
from datetime import datetime
from PySide6.QtCore import QObject, QThread, Signal, QTimer, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel
from utils.shared.loading import LoadingView
from utils.common.alertas import mostrar_mensaje
from modules.empresa.softwareconfiguracion import SoftwareConfiguracion
from services.reportes.automatico.arbol_fantasma import ArbolFantasma
from services.reportes.automatico.proveedores import PROVEEDORES
from services.reportes.automatico.renderizador import renderizar
from services.reportes.automatico.catalogo_graficas import MODULOS, TIPOS
from services.reportes.automatico import historial
from services.reportes.automatico import graficas_nuevas as tilt

VISTA_REPORTE = {
    "ACELEROGRAFOS": ("Acelerografos", "Acelerografo"),
    "INCLINOMETROS": ("Inclinometros", "Inclinometro"),
    "TDR": ("Sondajes", "Sondajetdr"),
    "DESPLAZAMIENTO": ("Desplazamiento", "Prisma"),
    "VELOCIDAD": ("Velocidad", "Prisma"),
    "PIEZOMETROS": ("Piezometros", "Piezometro"),
    "CELDAS": ("Celdas", "Celda"),
    "ANALISIS": ("Analisis", "Prisma"),
    "TILTMETER": ("Tiltmeter", "Tiltmeter"),
}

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
                print("PEDIDO:", p)
                print("LISTA:", lista)
                proveedor = (tilt.proveedor if p["modulo"] == "TILTMETER"
                             else PROVEEDORES[p["modulo"]][0])
                k = proveedor(p, lista, self.cfg)
                print("RESULTADO:", "con datos" if k else "vacío")
                resultados.append((k, None if k else "sin datos en el rango"))
            except Exception as e:
                traceback.print_exc()
                resultados.append((None, f"error: {e}"))
        self.terminado.emit(resultados)


class ReporteAutomaticoService(QObject):
    finalizado = Signal()          # se emite al terminar de dibujar/guardar
    _PENDIENTES = {}               # {idproyecto: [pedidos]}  (compartido entre instancias)

    def __init__(self, main, idproyecto, nombreproyecto, arbol=None):
        super().__init__(main)
        self.main, self.idproyecto, self.nombreproyecto = main, idproyecto, nombreproyecto
        self.arbol = arbol or ArbolFantasma(idproyecto, nombreproyecto)

    # ── A) al darle "Aplicar": solo encola y avisa ──
    def generar(self, pedidos, destino="GENERAL"):
        if not pedidos:
            mostrar_mensaje("Informe Automático", "No hay gráficas para agregar.", "advertencia")
            return
        cola = self._PENDIENTES.setdefault(self.idproyecto, [])
        for p in pedidos:
            p = dict(p)
            p["destino"] = destino
            cola.append(p)
        nombre_destino = {"GENERAL": "Reporte General", "ANEXO1": "Anexo 1", "ANEXO2": "Anexo 2"}[destino]
        mostrar_mensaje("Informe Automático",
                        f"Se agregaron {len(pedidos)} gráfica(s) al {nombre_destino}.", "informacion")

    @classmethod
    def hay_pendientes(cls, idproyecto):
        return bool(cls._PENDIENTES.get(idproyecto))

    # ── B) al darle "Refrescar informe": aquí sí se dibuja ──
    def procesar_pendientes(self):
        pedidos = self._PENDIENTES.pop(self.idproyecto, [])
        if not pedidos:
            self.finalizado.emit()
            return
        self._cfg = SoftwareConfiguracion.obtenerDataSoftware()
        self._trabajos, self._omitidos, self._slides = [], [], []
        for p in pedidos:
            p["id_proyecto"] = self.idproyecto
            if p["modulo"] == "TILTMETER":
                lista, nombre = tilt.lista_para(p)
            else:
                lista, nombre = self.arbol.lista_para(p)
            if not lista:
                self._omitidos.append(f"{p.get('nombre_componente', p['id_componente'])} – {p['modulo']}: sin equipos")
                continue
            p["nombre_componente"] = nombre
            self._trabajos.append((p, lista))
        if not self._trabajos:
            self.finalizado.emit()
            return

        self._loading = LoadingView.mostrarLoading()
        self._label = QLabel("Obteniendo datos...")
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setStyleSheet("color:white;font-weight:bold;padding:4px;"
                                  "background-color:rgba(0,0,0,170);border-radius:4px;")
        self._loading.layout().addWidget(self._label)
        self._loading.setWindowModality(Qt.ApplicationModal)
        self._loading.show()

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
        if motivo:
            self._omitidos.append(f"{etiqueta}: {motivo}")
        else:
            try:
                png = (tilt.renderizar(p, k) if p["modulo"] == "TILTMETER"
                       else renderizar(p, k, self._cfg))
                self._slides.append({
                    "png": png,
                    "modulo": p["modulo"], "tipo": p["tipo"],
                    "id_componente": str(p["id_componente"]).partition("|")[0],
                    "titulo": f"{TIPOS[p['modulo']][p['tipo']]} - {p['nombre_componente']}",
                    "periodo": f"{k['fi'][:10]} a {k['ff'][:10]}" if k.get("fi") and k.get("ff") else "",
                    "etiqueta": f"{MODULOS[p['modulo']]} · {TIPOS[p['modulo']][p['tipo']]} · {p['nombre_componente']}",
                    "destino": p["destino"],
                })
            except Exception as e:
                traceback.print_exc()
                self._omitidos.append(f"{etiqueta}: error al dibujar ({e})")
        self._i += 1
        QTimer.singleShot(0, self._siguiente)

    # ── 4) guardar las gráficas dentro del informe de la aplicación ──
    def _finalizar(self):
        self._loading.close()
        from controllers.ReporteController import ReporteController
        from utils.common.metodosGenerales import MetodosGenerales
        for s in self._slides:
            try:
                with Image.open(io.BytesIO(s["png"])) as imagen:
                    recortada = MetodosGenerales.recortarImagenEspacioBlanco(imagen)
                    blob = MetodosGenerales.convertir_imagen_a_blob_buffer(recortada)
                try:
                    idcomp = int(s["id_componente"])
                except ValueError:
                    idcomp = s["id_componente"]
                vista, tipoequipo = VISTA_REPORTE[s["modulo"]]
                data = {
                    "id_componente": idcomp,
                    "vista_reporte": vista,
                    "tipo_grafico": s["tipo"],
                    "imagen_grafica": blob,
                    "titulo_grafica": s["titulo"],
                    "descripcion_grafica": f"Período: {s['periodo'] or 'no especificado'}",
                    "tipo_reporte": s["destino"],
                    "tipo_equipo": tipoequipo,
                    "origen": "auto",
                }
                resultado = ReporteController.ctrlGuardarImagenReporte(data)
                print("GUARDADO:", resultado, {c: v for c, v in data.items() if c != "imagen_grafica"})
                if resultado is False:
                    self._omitidos.append(f"{s['titulo']}: no se pudo guardar en el informe")
                else:
                    historial.guardar(self.idproyecto, s["etiqueta"], s["png"])
            except Exception as e:
                traceback.print_exc()
                self._omitidos.append(f"{s['titulo']}: error al guardar ({e})")

        if self._omitidos:
            mostrar_mensaje("Informe Automático",
                            "Omitidos:\n- " + "\n- ".join(self._omitidos), "advertencia")
        self.finalizado.emit()