MODULOS = {
    "DESPLAZAMIENTO": "Desplazamiento",
    "VELOCIDAD": "Velocidad",
    "PIEZOMETROS": "Piezómetros",
    "CELDAS": "Celdas",
    "ACELEROGRAFOS": "Acelerógrafos",
    "INCLINOMETROS": "Inclinómetros",
    "TDR": "TDR",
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
        'PP': 'Presión de Poros', 'PB': 'Presión Barométrica',
        'FP': 'Frecuencia', 'TP': 'Temperatura',
    },
    "CELDAS": {
        'VI': 'Velocidad Incremental', 'AC': 'Asentamiento Cota',
        'AI': 'Asentamiento Incremental', 'AA': 'Asentamiento Acumulado',
        'AF': 'Frecuencia', 'AT': 'Temperatura',
    },
    # ── Instrumentos nuevos (códigos propuestos: ajústalos a los de tus proveedores) ──
    "ACELEROGRAFOS": {
        'MGE': 'Magnitud de Eventos', 'ACE': 'Aceleración de Eventos',
        'ACL': 'Aceleración', 'VEL': 'Velocidad', 'DSP': 'Desplazamiento',
    },
    "INCLINOMETROS": {
        'AI3D': 'Desplaz. Acumulado e Incremental',
        'DAAB': 'Desplaz. Acumulado AB', 'DIAB': 'Desplaz. Incremental AB',
        'DANE': 'Desplaz. Acumulado NE', 'DINE': 'Desplaz. Incremental NE',
        'PAAB': 'Posición Absoluta AB', 'PANE': 'Posición Absoluta NE',
        'CSAB': 'Checksum AB', 'VSEG': 'Velocidad por Segmento',
    },
    "TDR": {
        'IP': 'Impedancia/Profundidad', 'PI': 'Profundidad/Impedancia',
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

# Aceleración
UNIDADES_ACEL_EVENTOS = [("Gravedad (g)", "G"), ("cm/s²", "GAL")]
UNIDADES_ACEL = [("m/s²", "MS2"), ("cm/s²", "GAL"), ("g", "G"), ("mg", "MG")]
FACTORES_ACEL = {"G": 1, "MS2": 9.80665, "GAL": 980.665, "MG": 1000}
_SUF_ACEL = {"G": "g", "MS2": "m/s²", "GAL": "cm/s²", "MG": "mg"}

# Velocidad por segundo (acelerógrafos); el factor coincide con _SUF_LONG
_VEL_S = [("m/s", 1), ("cm/s", 100), ("mm/s", 1000)]
_SIN_UNIDAD = [("No aplica", 1)]

TIEMPOS = [("Fechas", "FECHA"), ("Días", "DIA"), ("Horas", "HORA")]
_FECHAS = [("Fechas", "FECHA")]
_T_EVENTO = [("Tiempo del evento (s)", "SEG")]
_PROF = [("Profundidad", "PROF")]

# (módulo, tipo) -> opciones de unidad; ("MODULO", "*") = valor por defecto del módulo
UNIDADES_CFG = {
    **{("DESPLAZAMIENTO", a): [("Grados", 1)] for a in ANGULOS},
    ("VELOCIDAD", "*"): UNIDADES_VELOCIDAD,
    ("PIEZOMETROS", "NF"): _SIN_UNIDAD, ("PIEZOMETROS", "PB"): _SIN_UNIDAD,
    ("PIEZOMETROS", "FP"): _SIN_UNIDAD, ("PIEZOMETROS", "TP"): _SIN_UNIDAD,
    ("CELDAS", "AC"): _SIN_UNIDAD, ("CELDAS", "AF"): _SIN_UNIDAD,
    ("CELDAS", "AT"): _SIN_UNIDAD,
    ("ACELEROGRAFOS", "MGE"): _SIN_UNIDAD,
    ("ACELEROGRAFOS", "ACE"): UNIDADES_ACEL_EVENTOS,
    ("ACELEROGRAFOS", "ACL"): UNIDADES_ACEL,
    ("ACELEROGRAFOS", "VEL"): _VEL_S,
    ("ACELEROGRAFOS", "DSP"): UNIDADES_LONGITUD,
    ("INCLINOMETROS", "CSAB"): _SIN_UNIDAD,
    ("INCLINOMETROS", "*"): UNIDADES_LONGITUD,
    ("TDR", "*"): UNIDADES_LONGITUD,
    ("PIEZOMETROS", "PP"): _SIN_UNIDAD,
}

# (módulo, tipo) -> opciones de Eje X; si no existe, usa TIEMPOS
TIEMPOS_CFG = {
    ("ACELEROGRAFOS", "MGE"): _FECHAS,
    ("ACELEROGRAFOS", "ACE"): _FECHAS,
    ("ACELEROGRAFOS", "ACL"): _T_EVENTO,
    ("ACELEROGRAFOS", "VEL"): _T_EVENTO,
    ("ACELEROGRAFOS", "DSP"): _T_EVENTO,
    ("INCLINOMETROS", "*"): _PROF,
    ("TDR", "IP"): _PROF,
    ("TDR", "PI"): [("Impedancia", "IMP")],
}


def _buscar(cfg, modulo, tipo, defecto):
    return cfg.get((modulo, tipo)) or cfg.get((modulo, "*")) or defecto


def unidades_para(modulo, tipo=None):
    return _buscar(UNIDADES_CFG, modulo, tipo, UNIDADES_LONGITUD)


def tiempos_para(modulo, tipo=None):
    return _buscar(TIEMPOS_CFG, modulo, tipo, TIEMPOS)

UNIDAD_DEFECTO = {
    ("ACELEROGRAFOS", "ACE"): "GAL", ("ACELEROGRAFOS", "ACL"): "GAL",
    ("ACELEROGRAFOS", "VEL"): 100,   ("ACELEROGRAFOS", "DSP"): 100,
}


def unidad_por_defecto(modulo, tipo=None):
    return UNIDAD_DEFECTO.get((modulo, tipo), unidades_para(modulo, tipo)[0][1])


def tiempo_idx(modulo, tiempo):
    """Desplazamiento usa DIA=4 y HORA=3; los demás DIA=3 y HORA=4 (igual que las vistas).
    OJO: los módulos nuevos (ACELEROGRAFOS, INCLINOMETROS, TDR) caen en el 'else';
    ajustar cuando se definan sus vistas/consultas."""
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
    "PP": ("Presión de Poros", "Presión de Poros (MPa)"),
}
_CE = {
    "VI": ("Velocidad Incremental", "Velocidad ({u}/mes)"),
    "AC": ("Asentamiento en Cota", "Asentamiento (msnm)"),
    "AI": ("Asentamiento Incremental", "Asentamiento ({u})"),
    "AA": ("Asentamiento Acumulado", "Asentamiento ({u})"),
    "AF": ("Frecuencia", "Frecuencia (Hz)"),
    "AT": ("Temperatura", "Temperatura (°C)"),
}
_AC = {
    "MGE": ("Magnitud de Eventos", "Magnitud"),
    "ACE": ("Aceleración de Eventos", "Aceleración ({a})"),
    "ACL": ("Aceleración", "Aceleración ({a})"),
    "VEL": ("Velocidad", "Velocidad ({u}/s)"),
    "DSP": ("Desplazamiento", "Desplazamiento ({u})"),
}
_IN = {
    "DA": ("Desplazamiento Acumulado", "Desplazamiento ({u})"),
    "DI": ("Desplazamiento Incremental", "Desplazamiento ({u})"),
    "DAAB": ("Desplazamiento Acumulado AB", "Desplazamiento ({u})"),
    "DIAB": ("Desplazamiento Incremental AB", "Desplazamiento ({u})"),
    "DANE": ("Desplazamiento Acumulado NE", "Desplazamiento ({u})"),
    "DINE": ("Desplazamiento Incremental NE", "Desplazamiento ({u})"),
    "PAAB": ("Posición Absoluta AB", "Posición ({u})"),
    "PANE": ("Posición Absoluta NE", "Posición ({u})"),
    "CSAB": ("Checksum AB", "Checksum"),
}
_TD = {
    "IP": ("Impedancia vs Profundidad", "Impedancia"),
    "PI": ("Profundidad vs Impedancia", "Profundidad ({u})"),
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
    if modulo == "ACELEROGRAFOS":
        t, y = _AC[tipo]
        return t, y.format(a=_SUF_ACEL.get(unidad, "g"), u=_SUF_LONG.get(unidad, "m"))
    if modulo == "INCLINOMETROS":
        t, y = _IN[tipo]
        return t, y.format(u=_SUF_LONG.get(unidad, "m"))
    if modulo == "TDR":
        t, y = _TD[tipo]
        return t, y.format(u=_SUF_LONG.get(unidad, "m"))
    t, y = _CE[tipo]
    return t, y.format(u=_SUF_LONG.get(unidad, "m"))

    # (módulo, tipo de equipo) -> claves de unidad permitidas.
# Si el tipo no aparece aquí, se permiten todas las unidades de la gráfica.
UNIDADES_PERMITIDAS = {
    # EJEMPLO: ajusta a lo que realmente soporta cada tipo
    # ("ACELEROGRAFOS", "XML"): {"G", "MS2"},
    # ("ACELEROGRAFOS", "FTP/API"): {"GAL"},
}


def unidades_filtradas(modulo, tipo, tipos_equipo):
    """Unidades de la gráfica que sirven para todos los tipos de equipo marcados."""
    opciones = unidades_para(modulo, tipo)
    permitidas = None
    for te in tipos_equipo:
        p = UNIDADES_PERMITIDAS.get((modulo, te))
        if p is not None:
            permitidas = p if permitidas is None else (permitidas & p)
    if permitidas is None:
        return opciones
    filtradas = [o for o in opciones if o[1] in permitidas]
    return filtradas or opciones



# ───────── ANÁLISIS ─────────
MODULOS["ANALISIS"] = "Análisis"
TIPOS["ANALISIS"] = {
    "IVP": "Inversa de la Velocidad", "TRAY": "Trayectoria", "STER": "Estereografía",
    "VEN": "Variación Este y Norte", "VAC": "Variación en Cota",
    "HIST": "Histograma", "REPR": "Resumen de Prismas",
}
UNIDADES_CFG[("ANALISIS", "*")] = _SIN_UNIDAD
UNIDADES_CFG[("ANALISIS", "IVP")] = [
    ("Día/metros", "DM"), ("Día/centímetros", "DCM"), ("Día/milímetros", "DMM"),
    ("Hora/metros", "HM"), ("Hora/centímetros", "HCM"), ("Hora/milímetros", "HMM"),
]
TIEMPOS_CFG[("ANALISIS", "*")] = _FECHAS
TIEMPOS_CFG[("ANALISIS", "IVP")] = TIEMPOS

TIPOS["PIEZOMETROS"]["VPE"] = "Variación de nivel post evento"
TIPOS["CELDAS"]["MCV"] = "Mapa de calor de velocidad"
UNIDADES_CFG[("PIEZOMETROS", "VPE")] = _SIN_UNIDAD
UNIDADES_CFG[("CELDAS", "MCV")] = _SIN_UNIDAD

# ───────────── Tiltmeter ─────────────
MODULOS["TILTMETER"] = "Tiltmeter"
TIPOS["TILTMETER"] = {
    "VAXY": "Variación Angular",
    "temperatura": "Temperatura",
    "versus": "X vs Y",
}
TIEMPOS_CFG[("TILTMETER", "*")] = _FECHAS

_unidades_base = unidades_para


def unidades_para(modulo, tipo=None):
    if modulo == "TILTMETER":
        if tipo == "temperatura":
            return [("Celsius (°C)", 1)]
        return [("Grados (°)", 1)]
    return _unidades_base(modulo, tipo)

def unidades_para(modulo, calculo):
    if modulo == "TILTMETER":
        return [("Grados (°)", 1)]
    return _unidades_base(modulo, calculo)