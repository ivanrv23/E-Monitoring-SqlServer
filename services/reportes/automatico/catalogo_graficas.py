MODULOS = {
    "DESPLAZAMIENTO": "Desplazamiento",
    "VELOCIDAD": "Velocidad",
    "PIEZOMETROS": "Piezómetros",
    "CELDAS": "Celdas",
}

ANGULOS = {"DAH", "AHA", "AHI", "DAV", "AVA", "AVI"}

TIPOS = {
    "DESPLAZAMIENTO": {
        '3DA': 'Desplaz. Acumulado 3D', '3DI': 'Desplaz. Incremental 3D',
        '2DA': 'Desplaz. Acumulado 2D', '2DI': 'Desplaz. Incremental 2D',
        'SDA': 'Desplaz. Acumulado SD', 'SDI': 'Desplaz. Incremental SD',
        'DLA': 'Desplaz. Acumulado Longitudinal', 'DLI': 'Desplaz. Incremental Longitudinal',
        'DTA': 'Desplaz. Acumulado Transversal', 'DTI': 'Desplaz. Incremental Transversal',
        'DHA': 'Desplaz. Acumulado Altura', 'DHI': 'Desplaz. Incremental Altura',
        'DNA': 'Desplaz. Acumulado Norte', 'DNI': 'Desplaz. Incremental Norte',
        'DEA': 'Desplaz. Acumulado Este', 'DEI': 'Desplaz. Incremental Este',
        'DZA': 'Desplaz. Acumulado Cota', 'DZI': 'Desplaz. Incremental Cota',
        'DAH': 'Ángulo Horizontal', 'AHA': 'Ángulo Horizontal Acumulado',
        'AHI': 'Ángulo Horizontal Incremental', 'DAV': 'Ángulo Vertical',
        'AVA': 'Ángulo Vertical Acumulado', 'AVI': 'Ángulo Vertical Incremental',
    },
    "VELOCIDAD": {
        'VI3D': 'Velocidad Incremental 3D', 'VA3D': 'Velocidad Acumulada 3D',
        'VI2D': 'Velocidad Incremental 2D', 'VA2D': 'Velocidad Acumulada 2D',
        'VISD': 'Velocidad Incremental SD', 'VASD': 'Velocidad Acumulada SD',
    },
    "PIEZOMETROS": {
        'NF': 'Nivel Freático', 'NI': 'Nivel Incremental', 'NA': 'Nivel Acumulado',
        'PB': 'Presión Barométrica', 'FP': 'Frecuencia', 'TP': 'Temperatura',
    },
    "CELDAS": {
        'VI': 'Velocidad Incremental', 'AC': 'Asentamiento Cota',
        'AI': 'Asentamiento Incremental', 'AA': 'Asentamiento Acumulado',
        'AF': 'Frecuencia', 'AT': 'Temperatura',
    },
}

UNIDADES_LONGITUD = [("Metros", 1), ("Centímetros", 100), ("Milímetros", 1000)]
UNIDADES_VELOCIDAD = [
    ("Metros/día", "MD"), ("Centímetros/día", "CMD"), ("Milímetros/día", "MMD"),
    ("Metros/hora", "MH"), ("Centímetros/hora", "CMH"), ("Milímetros/hora", "MMH"),
]
FACTORES_VELOCIDAD = {"MD": 1, "CMD": 100, "MMD": 1000, "MH": 1/24, "CMH": 100/24, "MMH": 1000/24}
_SUF_VEL = {"MD": "m/d", "CMD": "cm/d", "MMD": "mm/d", "MH": "m/h", "CMH": "cm/h", "MMH": "mm/h"}
_SUF_LONG = {1: "m", 100: "cm", 1000: "mm"}

TIEMPOS = [("Fechas", "FECHA"), ("Días", "DIA"), ("Horas", "HORA")]


def unidades_para(modulo):
    return UNIDADES_VELOCIDAD if modulo == "VELOCIDAD" else UNIDADES_LONGITUD


def unidad_por_defecto(modulo):
    return "MD" if modulo == "VELOCIDAD" else 1


def tiempo_idx(modulo, tiempo):
    """Desplazamiento usa DIA=4 y HORA=3; los demás DIA=3 y HORA=4 (igual que las vistas)."""
    if modulo == "DESPLAZAMIENTO":
        mapa = {"FECHA": (2, "Fechas"), "DIA": (4, "Días"), "HORA": (3, "Horas")}
    else:
        mapa = {"FECHA": (2, "Fechas"), "DIA": (3, "Días"), "HORA": (4, "Horas")}
    return mapa.get(tiempo, mapa["FECHA"])


_PZ = {
    "NF": ("Nivel Freático en Cota", "Nivel Freático (msnm)"),
    "NI": ("Nivel Freático Incremental", "Nivel Incremental ({u})"),
    "NA": ("Nivel Freático Acumulado", "Nivel Acumulado ({u})"),
    "PB": ("Presión Barométrica Piezométrica", "Presión Barométrica (kPa)"),
    "FP": ("Frecuencia Piezométrica", "Frecuencia ({f})"),
    "TP": ("Temperatura Piezométrica", "Temperatura (°C)"),
}
_CE = {
    "VI": ("Velocidad Incremental", "Velocidad ({u}/mes)"),
    "AC": ("Asentamiento en Cota", "Asentamiento (msnm)"),
    "AI": ("Asentamiento Incremental", "Asentamiento ({u})"),
    "AA": ("Asentamiento Acumulado", "Asentamiento ({u})"),
    "AF": ("Frecuencia", "Frecuencia (Hz)"),
    "AT": ("Temperatura", "Temperatura (°C)"),
}


def etiquetas(modulo, tipo, unidad, extra=None):
    """Devuelve (titulo, etiqueta_y). Para VELOCIDAD, `unidad` es el código ('MD', 'MMH'...)."""
    if modulo == "DESPLAZAMIENTO":
        titulo = TIPOS[modulo][tipo].replace("Desplaz.", "Desplazamiento")
        if tipo in ANGULOS:
            return titulo, "Ángulo (°)"
        return titulo, f"Desplazamiento ({_SUF_LONG.get(unidad, 'm')})"
    if modulo == "VELOCIDAD":
        return TIPOS[modulo][tipo], f"Velocidad ({_SUF_VEL.get(unidad, 'm/d')})"
    if modulo == "PIEZOMETROS":
        t, y = _PZ[tipo]
        return t, y.format(u=_SUF_LONG.get(unidad, "m"), f=extra)
    t, y = _CE[tipo]
    return t, y.format(u=_SUF_LONG.get(unidad, "m"))