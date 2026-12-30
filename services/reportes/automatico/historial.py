import os
import re
from datetime import datetime
from PySide6.QtCore import QStandardPaths


def carpeta(idproyecto):
    base = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    ruta = os.path.join(base, "informe_automatico", str(idproyecto))
    os.makedirs(ruta, exist_ok=True)
    return ruta


def guardar(idproyecto, titulo, png):
    limpio = re.sub(r'[\\/:*?"<>|]', "-", titulo)
    nombre = f"{datetime.now():%Y%m%d_%H%M%S_%f}__{limpio}.png"
    with open(os.path.join(carpeta(idproyecto), nombre), "wb") as f:
        f.write(png)

def listar(idproyecto):
    ruta = carpeta(idproyecto)
    return [(n.split("__", 1)[-1][:-4], os.path.join(ruta, n))
            for n in sorted(os.listdir(ruta), reverse=True)
            if n.endswith(".png") and n != "logo.png"]