import math
import re
import pandas as pd
from models.TiltmeterModel import TiltmeterModel


class TiltmeterController:

    @staticmethod
    def ctrlGuardarEquipo(proyecto, data):
        return TiltmeterModel.mdlGuardarEquipo(proyecto, data)

    @staticmethod
    def ctrlListarEquipos(proyecto):
        return TiltmeterModel.mdlListarEquipos(proyecto)

    @staticmethod
    def ctrlImportarExcel(proyecto, idcomponente, ruta):
        """Lee el FormatoTiltmeter (una hoja por equipo). Si el tiltmeter no
        existe en el componente, lo crea con los datos de la cabecera."""
        def numero(valor):
            return float(str(valor).replace(",", "."))

        try:
            hojas_leidas = []
            for hoja, df in pd.read_excel(ruta, sheet_name=None, header=None).items():
                cabecera, inicio = {}, None
                for i, fila in enumerate(df.itertuples(index=False)):
                    if str(fila[0]).strip().lower() == "fecha":
                        inicio = i + 1
                        break
                    # pares "Etiqueta: | valor"
                    for j in range(len(fila) - 1):
                        etiqueta = str(fila[j]).strip().lower()
                        if etiqueta.endswith(":") and pd.notna(fila[j + 1]):
                            cabecera[etiqueta.split()[0].rstrip(":")] = fila[j + 1]
                if inicio is None or df.shape[1] < 4:
                    return False, f"La hoja '{hoja}' no tiene el formato de Tiltmeter."
                nombre = str(cabecera.get("nombre", "")).strip()
                if not nombre:
                    return False, f"Falta el nombre en la hoja '{hoja}'."
                coords = [numero(cabecera.get(c, 0))
                          for c in ("este", "norte", "elevación", "azimuth")]

                filas = []
                for n, fila in enumerate(df.iloc[inicio:].itertuples(index=False), inicio + 1):
                    fecha, hora, x, y = fila[0], fila[1], fila[2], fila[3]
                    temp = fila[4] if len(fila) > 4 else None
                    if pd.isna(fecha) and pd.isna(x) and pd.isna(y):
                        continue
                    try:
                        if isinstance(fecha, str):
                            fecha = pd.to_datetime(fecha.strip(), format="%d/%m/%Y")
                        hora = "00:00:00" if pd.isna(hora) else str(hora).strip()
                        momento = pd.to_datetime(f"{fecha:%Y-%m-%d} {hora}")
                        filas.append((f"{momento:%Y-%m-%d %H:%M:%S}", numero(x), numero(y),
                                      None if pd.isna(temp) else numero(temp)))
                    except (ValueError, TypeError):
                        return False, f"Revise la fila {n} de la hoja '{hoja}'."
                if filas:
                    hojas_leidas.append((nombre, coords, filas))
        except Exception as e:
            print("Error al leer el Excel de tiltmeter:", e)
            return False, f"No se pudo leer el archivo: {e}"

        if not hojas_leidas:
            return False, "El archivo no tiene datos."

        def buscar(nombre):
            for e in TiltmeterModel.mdlListarEquipos(proyecto):
                if e[1] == idcomponente and str(e[3]).strip().lower() == nombre.lower():
                    return e[4]
            return None

        total, creados = 0, 0
        for nombre, coords, filas in hojas_leidas:
            idequipo = buscar(nombre)
            if idequipo is None:
                respuesta = TiltmeterModel.mdlGuardarEquipo(
                    proyecto, [nombre, *coords, idcomponente, 1])
                if respuesta == "NO":
                    return False, f"'{nombre}' ya existe como otro tipo de equipo."
                idequipo = buscar(nombre) if respuesta else None
                if idequipo is None:
                    return False, f"No se pudo crear el tiltmeter '{nombre}'."
                creados += 1
            nuevas = TiltmeterModel.mdlGuardarLecturas(proyecto, idequipo, filas)
            if nuevas is None:
                return False, "Error al guardar en la base de datos."
            total += nuevas
        return True, f"Tiltmeters creados: {creados}. Lecturas nuevas: {total}"

    @staticmethod
    def convertir(grados, unidad):
        if unidad == "mm_m":
            return math.tan(math.radians(grados)) * 1000
        if unidad == "rad":
            return math.radians(grados)
        return grados

    @staticmethod
    def ctrlObtenerSeries(proyecto, marcados, unidad):
        """Valores de cada eje tal como están en la tabla."""
        series = []
        for _, instrumentos in marcados:
            for nombre, idinstru in instrumentos:
                filas = TiltmeterModel.mdlObtenerLecturas(proyecto, idinstru)
                if not filas:
                    continue
                conv = TiltmeterController.convertir
                series.append({
                    "nombre": nombre,
                    "fechas": [f[0] for f in filas],
                    "A": [conv(float(f[1]), unidad) for f in filas],
                    "B": [conv(float(f[2]), unidad) for f in filas],
                    "T": [float(f[3]) if f[3] is not None else math.nan for f in filas],
                })
        return series

    @staticmethod
    def ctrlGuardarLecturas(proyecto, idtiltmeter, filas):
        return TiltmeterModel.mdlGuardarLecturas(proyecto, idtiltmeter, filas)

    @staticmethod
    def ctrlObtenerLectura(proyecto, iddetalle):
        return TiltmeterModel.mdlObtenerLectura(proyecto, iddetalle)

    @staticmethod
    def ctrlActualizarLectura(proyecto, data):
        return TiltmeterModel.mdlActualizarLectura(proyecto, data)

    @staticmethod
    def ctrlCambiarEstado(proyecto, ids):
        return TiltmeterModel.mdlCambiarEstado(proyecto, ids)

    @staticmethod
    def ctrlEliminarLecturas(proyecto, ids):
        return TiltmeterModel.mdlEliminarLecturas(proyecto, ids)

    @staticmethod
    def ctrlObtenerEquipo(idinstrumento):
        return TiltmeterModel.mdlObtenerEquipo(idinstrumento)

    @staticmethod
    def ctrlActualizarEquipo(idinstrumento, idequipo, data):
        return TiltmeterModel.mdlActualizarEquipo(idinstrumento, idequipo, data)

    @staticmethod
    def ctrlEliminarEquipo(proyecto, idinstrumento, idequipo):
        return TiltmeterModel.mdlEliminarEquipo(proyecto, idinstrumento, idequipo)