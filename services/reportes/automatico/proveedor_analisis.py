"""Gráficas del módulo Análisis para el Informe Automático."""
from PySide6.QtWidgets import QVBoxLayout, QLabel, QComboBox
from controllers.AnalisisController import AnalisisController

# unidad -> (factor, etiqueta del eje Y)
_IV = {
    "DM": (1, "d/m"), "DCM": (1 / 100, "d/cm"), "DMM": (1 / 1000, "d/mm"),
    "HM": (24, "h/m"), "HCM": (24 / 100, "h/cm"), "HMM": (24 / 1000, "h/mm"),
}


def _prismas(lista):
    """Misma estructura que AnalisisView.obtenerListaEquiposMarcados(lista, 'Prismas')."""
    return [(region, equipos)
            for region, instrumentos in (lista or {}).items()
            for tipo, equipos in instrumentos.items()
            if tipo[0] == "Prismas" and equipos]


def obtener(pedido, lista, cfg):
    prismas = _prismas(lista)
    if not prismas:
        return None
    idp, tipo, filtrado = pedido["id_proyecto"], pedido["tipo"], cfg[16]
    # Sin rango manual: último mes con datos, igual que Desplazamiento
    from services.reportes.automatico.proveedores import _rango, _rango_prismas
    fi, ff = _rango(pedido, _rango_prismas)
    print("ANALISIS:", tipo, "| rango:", fi, "a", ff, "| prismas:", prismas)
    componente, listaprismas = prismas[0]
    nombre, idinstrumento, tipoprisma = listaprismas[0]
    extra = None

    if tipo == "IVP":
        factor = _IV[pedido["unidad"]][0]
        datos = AnalisisController.ctrlCalcularDatosGrafica(idp, prismas, fi, ff, "IV", filtrado, factor)
    elif tipo == "TRAY":
        datos = AnalisisController.ctrlCalcularDatosTrayectoria(idp, prismas, fi, ff, filtrado)
    elif tipo == "STER":
        datos = AnalisisController.ctrlDatosTrendPlunge(prismas, fi, ff, filtrado)
        extra = AnalisisController.ctrObtenerDataEstereografia(idp)
    elif tipo in ("VEN", "VAC"):
        datos = AnalisisController.ctrlObtenerVariacionCoordenadas(idp, prismas, fi, ff, filtrado)
    elif tipo == "HIST":  # solo el primer prisma del componente, desplaz. acumulado 3D
        datos = AnalisisController.ctrlTraerDataHistograma(
            idp, nombre, componente[1], tipoprisma, "3DA", fi, ff, filtrado, cfg[15])
        extra = nombre
    else:  # REPR: resumen mensual de los prismas del componente
        nombres = {p[0] for _, equipos in prismas for p in equipos}
        filas = AnalisisController.ctrlObtenerResumenPrismas(idp, 30) or []
        datos = [f for f in filas if f[0] in nombres]

    if not datos and not extra:
        return None
    return {"datos": datos, "extra": extra, "fi": str(fi), "ff": str(ff), "rango": (fi, ff)}


def graficar(w, pedido, paquete, cfg):
    from utils.shared.graficaDesplazamientoVelocidad import (
        procesar_grafica, procesar_grafica_analisis, procesar_grafica_histograma)
    from modules.analisis.graficarTrayectoriaEstereografia import GraficarEstereografiaTrayectoria as G
    from modules.analisis.graficar_barras import GraficarResumenEquipos

    if w.layout() is None:
        w.setLayout(QVBoxLayout())
    idp, tipo, filtrado = pedido["id_proyecto"], pedido["tipo"], cfg[16]
    datos, extra = paquete["datos"], paquete["extra"]
    rango = paquete["rango"] if filtrado == 0 else ()

    if tipo == "IVP":
        factor, sufijo = _IV[pedido["unidad"]]
        tiempo = pedido["tiempo"]
        idx_fecha, ejex = {"FECHA": (2, "Fechas"), "DIA": (3, "Días"), "HORA": (4, "Horas")}[tiempo]
        procesar_grafica(w, QLabel(w), datos, 1, idx_fecha, 6, ejex, f"Inversa velocidad ({sufijo})",
                         "IV", factor, tiempo, "Inversa de la Velocidad", idp, "ANALISIS",
                         None, None, None, *rango, voladura_data=None)
    elif tipo == "TRAY":
        w._vistas = QComboBox(w)
        w._vistas.addItem("Planta", "Planta")
        w._vistas.hide()
        G.graficar_trayectoria(w, datos, w._vistas, "estatico")
    elif tipo == "STER":
        G.graficar_estereografia(w, datos, extra, "ecuatorial")
    elif tipo == "VEN":
        procesar_grafica_analisis(w, datos, 1, 3, 4, "Este (m)", "Norte (m)",
                                  "Variación en Este y Norte", "DIAS", "VEN", idp, *rango)
    elif tipo == "VAC":
        procesar_grafica_analisis(w, datos, 1, 2, 5, "Fechas", "Elevación (msnm)",
                                  "Variación en Cota", "FECHA", "VAC", idp, *rango)
    elif tipo == "HIST":
        procesar_grafica_histograma(w, datos, 10, extra, 5, "Desplazamiento (m)", "Frecuencia (u)",
                                    f"Histograma - Prisma {extra}")
    else:
        GraficarResumenEquipos.graficar_datos_en_widget(w, datos)


def umbrales(w, pedido, paquete):
    pass  # Análisis no dibuja umbrales


PROVEEDOR_ANALISIS = (obtener, graficar, umbrales)