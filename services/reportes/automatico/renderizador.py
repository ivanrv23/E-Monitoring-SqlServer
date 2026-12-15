import io
import traceback
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QApplication
from services.reportes.automatico.proveedores import PROVEEDORES

ANCHO, ALTO = 1200, 720     # tamaño del widget temporal; ajustable
DPI_EXPORT = 200


def renderizar(pedido, paquete, cfg):
    """Dibuja con las mismas funciones de la vista y devuelve los bytes PNG.
    Debe ejecutarse en el hilo principal (crea widgets Qt)."""
    import utils.shared.graficaDesplazamientoVelocidad as gdv
    _, graficar, umbrales = PROVEEDORES[pedido["modulo"]]

    original = gdv.mostrar_mensaje
    gdv.mostrar_mensaje = lambda *a, **k: None   # silencia el aviso "Ejes" en modo reporte

    w = QWidget()
    w.setAttribute(Qt.WA_DontShowOnScreen, True)
    w.resize(ANCHO, ALTO)
    w.show()
    QApplication.processEvents()
    try:
        graficar(w, pedido, paquete, cfg)
        QApplication.processEvents()

        canvas = w.mpl_canvas
        # recalcular la leyenda con el ancho real del canvas
        f = getattr(canvas, "actualizar_leyenda_func", None)
        if f:
            f()
        elif getattr(canvas, "_h_resize", None):
            canvas._h_resize(None)

        if pedido.get("umbrales", True):
            try:
                umbrales(w, pedido, paquete)
            except Exception:
                traceback.print_exc()

        print(f"[INFORME] canvas={canvas.get_width_height()} "
              f"fig={canvas.figure.get_size_inches()} dpi={canvas.figure.dpi}")
        buf = io.BytesIO()
        canvas.figure.savefig(buf, format="png", dpi=DPI_EXPORT, facecolor="white")
        return buf.getvalue()
    finally:
        gdv.mostrar_mensaje = original
        w.close()
        w.deleteLater()