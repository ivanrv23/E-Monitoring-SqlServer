import json
import os
import io
import traceback
import re
import shutil
from PySide6.QtGui import QIcon
from PySide6.QtCore import QSize
from PySide6.QtWidgets import (QApplication, QDialog, QVBoxLayout,
                               QListWidget, QListWidgetItem)
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QPushButton, QLabel, QHBoxLayout, QScrollArea,
                               QWidget, QMessageBox)
from modules.reportes.reporte import Reporte
from utils.generic.cargariconos import cargarIcono
from utils.generic.listaiconos import ListaIconos
from utils.common.alertas import mostrar_mensaje
from controllers.ReporteController import ReporteController
from utils.common.metodosGenerales import MetodosGenerales
from datetime import datetime, timedelta
from modules.empresa.softwareconfiguracion import SoftwareConfiguracion
from services.reportes.automatico.proveedores import PROVEEDORES
from services.reportes.automatico.renderizador import renderizar
from services.reportes.automatico.catalogo_graficas import tiempos_para
from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QTextEdit
from PySide6.QtCore import QUrl, Qt
from services.reportes.automatico import historial
from views.historial_view import texto_rango, texto_ejes
from views.tabla_aceleraciones import agregar_tabla_aceleraciones
from views.tabla_evento import agregar_tablas_evento
from views.tabla_instrumentos import agregar_secciones_instrumentos
from controllers.TiltmeterController import TiltmeterController
from services.reportes.automatico.arbol_fantasma import ArbolFantasma, POR_EQUIPO
from services.reportes.automatico.catalogo_graficas import MODULOS, TIPOS, unidades_para
from services.reportes.automatico.graficas_extra import (graficas_incli, graficas_celdas, tipo_por_nombre)
from services.reportes.automatico import graficas_nuevas

FMT = "%Y-%m-%d %H:%M:%S"

TEXTO_RESUMEN_EVENTOS = (
    "El viernes 27 de noviembre del 2026 a las 14:59:42 (hora local), ocurrió un sismo con "
    "epicentro ubicado a 37 km al SO de Espinar, Cusco; al oeste de Huayhuahuasi, "
    "Espinar, Cusco, el cual se encuentra a aproximadamente 40 km de la unidad. Las "
    "características sísmicas del evento se resumen en la Tabla 2 y la ubicación del "
    "epicentro en la Ilustración 1. El presente reporte documenta la respuesta de los "
    "sistemas de monitoreo geotécnico ante el evento sísmico registrado. La mayor "
    "aceleración registrada corresponde a la estación AT.CHABU, en la componente NS "
    "(1.016 cm/s²)."
)

CON_12H = {"DESPLAZAMIENTO", "VELOCIDAD", "PIEZOMETROS", "CELDAS"}


def _tiempo_horas(modulo, calculo, defecto):
    for item in tiempos_para(modulo, calculo):
        if "hora" in str(item[0]).lower():
            return item[1]
    return defecto


def _graficas_por_tipo(c, base, lista, cfg, fin, omitidos):
    if base["tipo"] == "VPE":
        return []
    """Una gráfica por cada tipo del módulo: [(nombre_tipo, png, png_12h)]."""
    modulo, salida = base["modulo"], []

    for tipo, nombre_tipo in TIPOS[modulo].items():
        if tipo != base["tipo"]:
            continue

        etiqueta = f"{c['grupo']} · {nombre_tipo} · {c['equipo']}"
        try:
            unidades = [v for _n, v in unidades_para(modulo, tipo)]
            unidad = c["unidad_valor"]
            if unidades and unidad not in unidades:
                unidad = unidades[0]
            tiempos = tiempos_para(modulo, tipo)
            p = dict(base, tipo=tipo, unidad=unidad, tiempo=tiempos[0][1])

            es_tilt = modulo == "TILTMETER"
            proveedor = graficas_nuevas.proveedor if es_tilt else PROVEEDORES[modulo][0]
            k = proveedor(p, lista, cfg)
            if modulo == "INCLINOMETROS":
                print("[DBG]", tipo, p["unidad"], p["tiempo"], p["fecha_inicio"], p["fecha_fin"], bool(k))

            if not k:
                omitidos.append(f"{etiqueta}: sin datos en el rango")
                continue
            png = graficas_nuevas.renderizar(p, k) if es_tilt else renderizar(p, k, cfg)

            png12 = None
            es_serie = any(valor == "FECHA" for _n, valor in tiempos)
            if modulo in CON_12H and es_serie:
                try:
                    p12 = dict(p, fecha_inicio=(fin - timedelta(hours=12)).strftime(FMT),
                               tiempo=_tiempo_horas(modulo, tipo, p["tiempo"]))
                    k12 = PROVEEDORES[modulo][0](p12, lista, cfg)
                    if k12:
                        png12 = renderizar(p12, k12, cfg)
                except Exception:
                    traceback.print_exc()

            salida.append((nombre_tipo, png, png12))
        except Exception as e:
            traceback.print_exc()
            omitidos.append(f"{etiqueta}: error ({e})")
    return salida


def graficar_anexos(vista, idproyecto, nombreproyecto, arbol=None):
    """Devuelve ([(titulo, detalle, png, png_12h)], [omitidos])."""
    cfg = SoftwareConfiguracion.obtenerDataSoftware()
    arbol = arbol or ArbolFantasma(idproyecto, nombreproyecto)
    imagenes, omitidos = [], []
    celdas, pos_celdas = [], None

    for c in vista.configuraciones():
        print("CFG:", c["seccion"], c["instrumento"], c["equipo"],
              c.get("id_componente"), c.get("calculo"), c.get("rango"))
        if c["seccion"] != "anexos":
            continue
        etiqueta = f"{c['grupo']} · {c['equipo']}"
        try:
            if c.get("unidad_valor") is None or not c.get("id_componente"):
                omitidos.append(f"{etiqueta}: vuelve a pulsar 'Aplicar a marcados'")
                continue
            modulo = c["instrumento"]
            if modulo == "CELDAS":
                if pos_celdas is None:
                    pos_celdas = len(imagenes)
                celdas.append(c)
                continue

            fin = datetime.now()
            ini = fin - timedelta(days=c["rango"]) if c["rango"] else datetime(2000, 1, 1)

            p = {
                "id_proyecto": idproyecto, "modulo": modulo,
                "id_componente": c["id_componente"], "tipo": c["calculo"],
                "unidad": c["unidad_valor"],
                "tiempo": None,
                "fecha_inicio": ini.strftime(FMT), "fecha_fin": fin.strftime(FMT),
                "pluviometro": True,
                "umbrales": True,
                "dias": c["rango"],
            }
            if modulo == "TILTMETER":
                lista, nombre = graficas_nuevas.lista_para(p)
            else:
                lista, nombre = arbol.lista_para(p)
            if not lista:
                omitidos.append(f"{etiqueta}: sin equipos")
                continue
            p["nombre_componente"] = nombre

            titulo = f"{c['grupo']} - {c['equipo']}"
            if graficas_nuevas.es_nuevo(p):      # mapa de calor, segmento, VPE
                nuevas = graficas_nuevas.generar(p, lista, cfg)
                for _cod, tit, img in nuevas:
                    imagenes.append((titulo, f"{c['equipo']} · {tit}", img, None))
                if not nuevas:
                    omitidos.append(f"{etiqueta}: sin datos para {c['calculo_nombre']}")
            else:
                for nombre_tipo, png, png12 in _graficas_por_tipo(c, p, lista, cfg, fin, omitidos):
                    imagenes.append((titulo, f"{c['equipo']} · {nombre_tipo}", png, png12))

        except Exception as e:
            traceback.print_exc()
            omitidos.append(f"{etiqueta}: {e}")


    g, o = [], []
    for c in celdas:
        try:
            nombre = c["calculo_nombre"]
            es_mapa = "mapa" in nombre.lower()
            if es_mapa:
                mapa = graficas_nuevas.mapas_celdas(idproyecto, [c], arbol)
                g += mapa
                if not mapa:
                    o.append(f"Celdas · {c['equipo']}: sin datos para el mapa")
            else:
                todas, om = graficas_celdas(idproyecto, [c], arbol, cfg)
                g += [x for x in todas if x[1].endswith(nombre)]
                o += om
        except Exception as e:
            traceback.print_exc()
            omitidos.append(f"Celdas: error ({e})")
    pos = len(imagenes) if pos_celdas is None else pos_celdas
    imagenes[pos:pos] = g
    omitidos += o
    return imagenes, omitidos

def equipos_por_modulo(idproyecto, nombreproyecto):
    arbol = ArbolFantasma(idproyecto, nombreproyecto)
    resultado = {}
    for modulo in MODULOS:
        if modulo == "TILTMETER":
            resultado[modulo] = sorted({(comp, str(idc)) for comp, idc, *_ in
                                        TiltmeterController.ctrlListarEquipos(idproyecto)})
            continue
        try:
            items = []   # (nombre, id_componente)
            for idc, nombre, equipos in arbol.listar_componentes(modulo):
                if modulo in POR_EQUIPO:
                    items += [(f"{nombre} – {eq}", f"{idc}|{eq}") for eq, _t in equipos]
                else:
                    items.append((nombre, str(idc)))
            resultado[modulo] = items
        except Exception as e:
            print(f"[Historial] no se pudo listar {modulo}: {e}")
            resultado[modulo] = []
    return resultado

def _ruta(idproyecto, nombre):
    return os.path.join(historial.carpeta(idproyecto), nombre)


def guardar(vista, idproyecto):
    datos = vista.leer()
    logo = None
    if vista.ruta_logo and os.path.isfile(vista.ruta_logo):
        logo = MetodosGenerales.convertir_imagen_a_blob(vista.ruta_logo)
    equipos = json.dumps(vista.configuraciones(), ensure_ascii=False, default=str)
    data = [idproyecto, datos.get("encabezado", ""), datos.get("pie", ""),
            datos.get("titulo", ""), datos.get("asunto", ""),
            datos.get("descripcion", ""), logo, equipos]
    return ReporteController.ctrlGuardarHistorial(data)


def cargar(vista, idproyecto, equipos=None, nombreproyecto=""):
    datos, ruta_logo = {}, None
    fila = ReporteController.ctrlObtenerHistorial(idproyecto)
    if fila:
        # orden de columnas: id_reporte, id_proyecto, encabezado, pie, titulo,
        # asunto, descripcion, logo, equipos
        datos = {"encabezado": fila[2] or "", "pie": fila[3] or "",
                 "titulo": fila[4] or "", "asunto": fila[5] or "",
                 "descripcion": fila[6] or "",
                 "equipos": json.loads(fila[8]) if fila[8] else []}
        if fila[7]:
            ruta_logo = _ruta(idproyecto, "logo.png")
            with open(ruta_logo, "wb") as f:
                f.write(fila[7])

    for clave, widget in vista.campos.items():
        valor = datos.get(clave, vista.iniciales.get(clave, ""))
        if isinstance(widget, QTextEdit):
            widget.setPlainText(valor)
        else:
            widget.setText(valor)
    vista.poner_logo(ruta_logo)

    if equipos is None:
        equipos = equipos_por_modulo(idproyecto, nombreproyecto)
    vista.cargar_equipos(equipos)

    for c in sorted(datos.get("equipos", []), key=lambda x: x.get("orden") or 0):
        if "seccion" not in c or "calculo_nombre" not in c:   # ignora formato viejo
            continue
        tabla = vista.secciones[c["seccion"]]["tabla"]
        for f in range(tabla.rowCount()):
            if (tabla.item(f, 1).data(Qt.UserRole), tabla.item(f, 0).text()) == (c["instrumento"], c["equipo"]):
                vista.asignar(c["seccion"], f,
                            {k: c.get(k) for k in ("instrumento", "calculo", "calculo_nombre",
                                                    "unidad", "unidad_valor", "rango", "ejes",
                                                    "orden")})
    for seccion in vista.secciones:
        vista.ordenar(seccion)
    vista.idproyecto = idproyecto

def _campo(parrafo, codigo):
    """Inserta un campo de Word (PAGE, NUMPAGES) en el párrafo."""
    run = parrafo.add_run()
    inicio = OxmlElement("w:fldChar"); inicio.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = codigo
    medio = OxmlElement("w:fldChar"); medio.set(qn("w:fldCharType"), "separate")
    valor = OxmlElement("w:t"); valor.text = "1"
    fin = OxmlElement("w:fldChar"); fin.set(qn("w:fldCharType"), "end")
    for el in (inicio, instr, medio, valor, fin):
        run._r.append(el)

def _configurar_encabezado_pie(doc, datos, ruta_logo, seccion=None):
    seccion = seccion or doc.sections[0]
    ancho = seccion.page_width - seccion.left_margin - seccion.right_margin

    # quitar las tabulaciones por defecto de los estilos Header/Footer
    doc.styles["Header"].paragraph_format.tab_stops.clear_all()
    doc.styles["Footer"].paragraph_format.tab_stops.clear_all()

    # Encabezado: logo a la izquierda, texto a la derecha
    p = seccion.header.paragraphs[0]
    p.text = ""
    p.paragraph_format.tab_stops.add_tab_stop(ancho, WD_TAB_ALIGNMENT.RIGHT)
    if ruta_logo and os.path.isfile(ruta_logo):
        p.add_run().add_picture(ruta_logo, height=Inches(0.5))
    p.add_run("\t" + datos.get("encabezado", ""))

    # Pie: texto a la izquierda, "Página X de Y" a la derecha
    f = seccion.footer.paragraphs[0]
    f.text = ""
    f.paragraph_format.tab_stops.add_tab_stop(ancho, WD_TAB_ALIGNMENT.RIGHT)
    f.add_run(datos.get("pie", "") + "\tPágina ")
    _campo(f, "PAGE")
    f.add_run(" de ")
    _campo(f, "NUMPAGES")

def _seccion_horizontal(doc, datos, ruta_logo):
    seccion = doc.add_section(WD_SECTION.NEW_PAGE)
    seccion.orientation = WD_ORIENT.LANDSCAPE
    ancho, alto = seccion.page_width, seccion.page_height
    seccion.page_width, seccion.page_height = max(ancho, alto), min(ancho, alto)
    # encabezado y pie propios, para que el texto derecho llegue al nuevo borde
    seccion.header.is_linked_to_previous = False
    seccion.footer.is_linked_to_previous = False
    _configurar_encabezado_pie(doc, datos, ruta_logo, seccion)


def _imagen(doc, png, ancho_max=8.5, alto_max=4.8):
    """Agranda la imagen lo más posible sin pasarse de la hoja."""
    pic = doc.add_picture(png)
    escala = min(Inches(ancho_max) / pic.width, Inches(alto_max) / pic.height)
    pic.width, pic.height = int(pic.width * escala), int(pic.height * escala)

def _tablas_tiltmeter(doc, idproyecto, configs):
    for c in configs:
        if c["seccion"] == "anexos" or c["instrumento"] != "TILTMETER":
            continue
        lista, nombre = graficas_nuevas.lista_para(
            {"id_proyecto": idproyecto, "id_componente": c["id_componente"]})
        series = graficas_nuevas._series(idproyecto, lista, "grados", c["rango"])
        if not series:
            continue
        calculo = c["calculo"]
        if calculo == "temperatura":
            columnas = ["T inicial (°C)", "T final (°C)"]
        elif calculo == "versus":
            columnas = ["X final (°)", "Y final (°)"]
        else:
            columnas = ["Variación X (°)", "Variación Y (°)"]

        doc.add_page_break()
        doc.add_heading(f"Tiltmeter - {nombre} · {c['calculo_nombre']}", level=1)
        titulos = ["Equipo", "Fecha inicial", "Fecha final"] + columnas
        tabla = doc.add_table(rows=1, cols=len(titulos))
        tabla.style = "Table Grid"
        for celda, texto in zip(tabla.rows[0].cells, titulos):
            celda.text = texto

        for equipo, df in series:
            ini, fin = df.iloc[0], df.iloc[-1]
            if calculo == "temperatura":
                valores = [ini["T"], fin["T"]]
            elif calculo == "versus":
                valores = [fin["X"], fin["Y"]]
            else:
                valores = [fin["X"] - ini["X"], fin["Y"] - ini["Y"]]
            fila = [equipo, f"{ini['fecha']:%d/%m/%Y}", f"{fin['fecha']:%d/%m/%Y}"]
            fila += ["—" if v != v else f"{v:.5f}" for v in valores]
            for celda, texto in zip(tabla.add_row().cells, fila):
                celda.text = texto

def generar_docx(vista, idproyecto, nombreproyecto=""):
    datos = vista.leer()
    doc = Document()
    _configurar_encabezado_pie(doc, datos, vista.ruta_logo)


    # ── Hoja 1: portada (solo título) ──

    for _ in range(8):
        doc.add_paragraph()          # espacio para bajar el título
    titulo_doc = doc.add_heading(datos.get("titulo", ""), level=0)
    titulo_doc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_page_break()

    # ── Hoja 2: resumen de eventos ──
    titulo_resumen = doc.add_heading(level=1)
    run = titulo_resumen.add_run("RESUMEN DEL EVENTO")
    run.font.size = Pt(20)                                   # más grande
    titulo_resumen.alignment = WD_ALIGN_PARAGRAPH.CENTER     # centrado
    titulo_resumen.paragraph_format.space_before = Pt(36)    # lo baja un poco
    titulo_resumen.paragraph_format.space_after = Pt(30)     # separa de la descripción

    p_desc = doc.add_paragraph(datos.get("descripcion", ""))
    p_desc.paragraph_format.space_after = Pt(36)             # espacio amplio hasta "Viernes 27..."

    p_texto = doc.add_paragraph(TEXTO_RESUMEN_EVENTOS)
    p_texto.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    doc.add_page_break()   
    agregar_tabla_aceleraciones(doc, idproyecto)
    agregar_tablas_evento(doc, vista.configuraciones())

    # ── Una hoja por instrumento ──
    agregar_secciones_instrumentos(
        doc, idproyecto,
        [c for c in vista.configuraciones() if c["instrumento"] != "TILTMETER"],
        ArbolFantasma(idproyecto, nombreproyecto))
    _tablas_tiltmeter(doc, idproyecto, vista.configuraciones())
    
    # ── Anexos (solo gráficas) ──
    configs = [c for c in vista.configuraciones() if c["seccion"] == "anexos"]
    if configs:
        # Hoja de portada "ANEXOS"
        rangos = {c["rango"] for c in configs}
        if len(rangos) != 1:
            ventana = "sobre la ventana de tiempo analizada"
        else:
            r = rangos.pop()
            ventana = "sobre todo el período analizado" if not r else f"sobre la ventana de {r} días analizada"

        _seccion_horizontal(doc, datos, vista.ruta_logo)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(24)
        p.paragraph_format.space_after = Pt(36)
        run = p.add_run("ANEXOS")
        run.bold = True
        run.font.name = "Arial"
        run.font.size = Pt(36)
        run.font.color.rgb = RGBColor(0x00, 0x52, 0x7A)
        sp = OxmlElement("w:spacing")            # separación entre letras
        sp.set(qn("w:val"), "120")
        run._r.get_or_add_rPr().append(sp)

        t = doc.add_paragraph()
        t.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        run = t.add_run(
            "Se adjuntan las gráficas generadas para cada familia de instrumentos "
            f"{ventana}. Las curvas son las que dibujan las páginas de monitoreo en vivo; "
            "no se han redibujado para este documento.")
        run.font.name = "Arial"
        run.font.size = Pt(10.5)

        # Una hoja por gráfica
        imagenes, omitidos = graficar_anexos(vista, idproyecto, nombreproyecto)
        print("[IMG] antes:", [x[1] for x in imagenes])
        imagenes = _guardar_graficas(idproyecto, imagenes)
        print("[IMG] después:", [x[1] for x in imagenes])
        print("[IMG] borradas:", _borradas(idproyecto))
        primero = {}
        for img in imagenes:
            primero.setdefault(img[0], len(primero))
        imagenes.sort(key=lambda x: primero[x[0]])
        anterior, ilus = None, 2          # la Ilustración 1 es la del epicentro
        for titulo_img, detalle, png, png12 in imagenes:
            if titulo_img != anterior:
                doc.add_page_break()
                doc.add_heading(titulo_img, level=1).alignment = WD_ALIGN_PARAGRAPH.CENTER
                anterior = titulo_img
            for datos_png, sufijo in ((png, ""), (png12, " · últimas 12 horas")):
                if datos_png is None:
                    continue
                _imagen(doc, io.BytesIO(datos_png))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                doc.paragraphs[-1].paragraph_format.keep_with_next = True
                cap = doc.add_paragraph()
                cap.paragraph_format.keep_with_next = True
                run = cap.add_run(f"Ilustración {ilus} {detalle}{sufijo}")
                run.italic = True
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor(0x5B, 0x86, 0xD6)
                run = doc.add_paragraph().add_run(f"Generado: {datetime.now():%d/%m/%Y - %H:%M}")
                run.bold = True
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor.from_string("0436B5")
                ilus += 1
        if omitidos:
            doc.add_page_break()
            doc.add_paragraph("Omitidos: " + "; ".join(omitidos))

    word = _ruta(idproyecto, "historial.docx")
    doc.save(word)
    pdf = _ruta(idproyecto, "historial.pdf")
    if os.path.isfile(pdf):
        os.remove(pdf)  # para no mostrar un PDF anterior si falla la conversión
    return word, pdf

def ruta_exportar(idproyecto, choice):
    return _ruta(idproyecto, "historial.docx" if choice == "Word" else "historial.pdf")

def _clave(texto):
    return re.sub(r'[\\/:*?"<>|]', "-", texto)[:120]


def _borradas(idproyecto):
    ruta = _ruta(idproyecto, "graficas_borradas.json")
    if not os.path.isfile(ruta):
        return set()
    with open(ruta, encoding="utf-8") as f:
        return set(json.load(f))


def _guardar_borradas(idproyecto, claves):
    with open(_ruta(idproyecto, "graficas_borradas.json"), "w", encoding="utf-8") as f:
        json.dump(sorted(claves), f, ensure_ascii=False)


def _guardar_graficas(idproyecto, imagenes):
    """Guarda los PNG y devuelve las gráficas sin las que el usuario borró."""
    destino = _ruta(idproyecto, "graficas")
    shutil.rmtree(destino, ignore_errors=True)
    os.makedirs(destino, exist_ok=True)
    borradas, resultado, n = _borradas(idproyecto), [], 1
    for titulo, detalle, png, png12 in imagenes:
        quedan = []
        for datos, sufijo in ((png, ""), (png12, " · últimas 12 horas")):
            nombre = _clave(detalle + sufijo)
            if datos is None or nombre in borradas:
                quedan.append(None)
                continue
            quedan.append(datos)
            with open(os.path.join(destino, f"{n:03d} {nombre}.png"), "wb") as f:
                f.write(datos)
            n += 1
        if any(quedan):
            resultado.append((titulo, detalle, *quedan))
    return resultado


def abrir_graficas(idproyecto):
    carpeta = _ruta(idproyecto, "graficas")
    dialog = QDialog(QApplication.activeWindow())
    dialog.setWindowTitle("Lista de Imágenes Reporte")
    dialog.resize(560, 600)

    layout = QVBoxLayout(dialog)
    encabezado = QHBoxLayout()
    for texto in ("Imagen", "Acciones"):
        lbl = QLabel(texto)
        lbl.setAlignment(Qt.AlignCenter)
        encabezado.addWidget(lbl)
    layout.addLayout(encabezado)

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    contenido = QWidget()
    filas = QVBoxLayout(contenido)
    scroll.setWidget(contenido)
    layout.addWidget(scroll)

    def borrar(archivo, fila):
        if QMessageBox.question(dialog, "Borrar imagen",
                                "¿Desea borrar esta imagen del reporte?") != QMessageBox.Yes:
            return
        nombre = os.path.splitext(archivo)[0].split(" ", 1)[1]
        _guardar_borradas(idproyecto, _borradas(idproyecto) | {nombre})
        os.remove(os.path.join(carpeta, archivo))
        Reporte._limpiarLayout(fila)
        filas.removeItem(fila)
        fila.deleteLater()

    archivos = sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []
    if not archivos:
        filas.addWidget(QLabel("No hay imágenes"), alignment=Qt.AlignCenter)
    for archivo in archivos:
        fila = QHBoxLayout()
        imagen = QLabel()
        imagen.setFixedSize(350, 200)
        imagen.setAlignment(Qt.AlignCenter)
        imagen.setPixmap(QPixmap(os.path.join(carpeta, archivo)).scaled(
            350, 200, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        imagen.setToolTip(os.path.splitext(archivo)[0])
        boton = QPushButton("Borrar")
        boton.setFixedSize(75, 50)
        cargarIcono(boton, ListaIconos.ICONOS["basura"])
        boton.clicked.connect(lambda *_, a=archivo, f=fila: borrar(a, f))
        fila.addWidget(imagen)
        fila.addWidget(boton)
        filas.addLayout(fila)
    filas.addStretch()

    def restaurar():
        _guardar_borradas(idproyecto, set())
        mostrar_mensaje("Gráficas", "Genere el reporte para recuperarlas.", "informacion")

    btn_restaurar = QPushButton("Restaurar borradas")
    btn_restaurar.clicked.connect(restaurar)
    layout.addWidget(btn_restaurar)
    dialog.exec()