from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
from pymseed import MS3TraceList


@dataclass
class Traza:
    tmin: float      # segundos UTC (epoch) de la primera muestra
    tmax: float      # segundos UTC (epoch) de la última muestra
    samprate: float
    ydata: np.ndarray

    def get_xdata(self):
        return self.tmin + np.arange(len(self.ydata)) / self.samprate


def leer_mseed(ruta, leer_datos=True):
    """Devuelve el primer tramo continuo del archivo miniSEED."""
    lista = MS3TraceList.from_file(ruta, unpack_data=leer_datos)
    for canal in lista:
        for tramo in canal:
            datos = np.array(tramo.np_datasamples) if leer_datos else np.empty(0)
            return Traza(tmin=tramo.starttime / 1e9,
                         tmax=tramo.endtime / 1e9,
                         samprate=tramo.samprate,
                         ydata=datos)
    raise ValueError(f"El archivo no contiene datos miniSEED: {ruta}")


def formatear_fecha_utc(segundos, formato="%Y-%m-%d"):
    return datetime.fromtimestamp(segundos, tz=timezone.utc).strftime(formato)