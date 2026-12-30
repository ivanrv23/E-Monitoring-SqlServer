import io
import traceback
from PySide6.QtCore import Qt, QBuffer, QIODevice
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QWidget, QApplication
from services.reportes.automatico.proveedores import PROVEEDORES

ANCHO, ALTO = 1200, 720     # tamaño del widget temporal; ajustable
DPI_EXPORT = 200


def _canvas_de(w):
    """Canvas de Matplotlib de un widget: el atributo mpl_canvas o un hijo que tenga 'figure'."""
    c = getattr(w, "mpl_canvas", None)
    if c is not None:
        return c
    for h in w.findChildren(QWidget):
        if hasattr(h, "figure"):
            return h
    return None


def _refrescar_leyenda(canvas):
    """Recalcula la leyenda con el ancho real del canvas."""
    f = getattr(canvas, "actualizar_leyenda_func", None)
    if f:
        f()
    elif getattr(canvas, "_h_resize", None):
        canvas._h_resize(None)


def _png(canvas):
    buf = io.BytesIO()
    canvas.figure.savefig(buf, format="png", dpi=DPI_EXPORT, facecolor="white")
    return buf.getvalue()


def _unir_horizontal(pngs):
    """Une varias imágenes PNG una al lado de la otra en un solo PNG."""
    imgs = [QImage.fromData(b, "PNG") for b in pngs]
    ancho = sum(i.width() for i in imgs)
    alto = max(i.height() for i in imgs)
    salida = QImage(ancho, alto, QImage.Format_RGB32)
    salida.fill(QColor("white"))
    pintor = QPainter(salida)
    x = 0
    for i in imgs:
        pintor.drawImage(x, 0, i)
        x += i.width()
    pintor.end()
    qb = QBuffer()
    qb.open(QIODevice.WriteOnly)
    salida.save(qb, "PNG")
    return bytes(qb.data())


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

        # Inclinómetros dibuja en dos paneles; el resto, en w directamente
        widgets = paquete.get("paneles") or [w]
        canvases = [_canvas_de(x) for x in widgets]
        if any(c is None for c in canvases):
            raise RuntimeError("No se encontró el canvas de Matplotlib en el widget")
        for c in canvases:
            _refrescar_leyenda(c)

        if pedido.get("umbrales", True):
            try:
                umbrales(w, pedido, paquete)
            except Exception:
                traceback.print_exc()

        for c in canvases:
            print(f"[INFORME] canvas={c.get_width_height()} "
                  f"fig={c.figure.get_size_inches()} dpi={c.figure.dpi}")
        pngs = [_png(c) for c in canvases]
        return pngs[0] if len(pngs) == 1 else _unir_horizontal(pngs)
    finally:
        gdv.mostrar_mensaje = original
        w.close()
        w.deleteLater()