import os
import io
import pandas as pd
from datetime import datetime
from pptx import Presentation
from pptx.util import Inches, Pt
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg as FigureCanvas

from controllers.DesplazamientoController import DesplazamientoController
from models.PrismaModel import PrismaModel
from utils.common.metodosGenerales import MetodosGenerales


class ReporteAutomaticoService:
    """Genera reportes automáticos en PPTX/Word/PDF reutilizando la lógica de gráficas."""
    
    def generar(self, config):
        """
        config: dict con:
          - idproyecto, fecha_inicio, fecha_fin
          - componentes: lista de {tipo, subtipo, prismas}
          - formato: 'PPTX' | 'DOCX' | 'PDF'
        """
        prs = Presentation()
        
        # Slide de portada
        self._agregar_portada(prs, config)
        
        # Generar una gráfica por cada componente
        for componente in config["componentes"]:
            self._procesar_componente(prs, config, componente)
        
        # Guardar
        ruta_salida = self._obtener_ruta_salida(config)
        prs.save(ruta_salida)
        return ruta_salida
    
    def _agregar_portada(self, prs, config):
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = "Informe Automático de Instrumentación"
        slide.placeholders[1].text = (
            f"Proyecto ID: {config['idproyecto']}\n"
            f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        )
    
    def _procesar_componente(self, prs, config, componente):
        """Genera UNA gráfica y la agrega como slide."""
        tipo = componente["tipo"]
        subtipo = componente["subtipo"]
        
        print(f"\n[REPORTE] Procesando componente: {tipo} - {subtipo}")
        
        # 1. Obtener datos (síncrono, sin worker)
        datos = self._obtener_datos(config, componente)
        print(f"[REPORTE] Datos obtenidos: {'SÍ' if datos else 'NO'}")
        
        if not datos:
            print(f"[REPORTE] ⚠️ Sin datos, agregando slide vacío")
            self._agregar_slide_vacio(prs, f"{tipo} {subtipo}", "Sin datos disponibles")
            return
        
        print(f"[REPORTE] ✅ Datos obtenidos correctamente, renderizando gráfica...")
        
        # 2. Renderizar gráfica en memoria (off-screen)
        imagen_bytes = self._renderizar_grafica(datos, config, componente)
        
        # 3. Agregar slide con la imagen (usando layout en blanco para máximo control)
        slide = prs.slides.add_slide(prs.slide_layouts[6])  # Layout en blanco
        
        # Agregar título manualmente con mejor control
        from pptx.util import Pt
        left = Inches(0.5)
        top = Inches(0.3)
        width = Inches(9)
        height = Inches(0.8)
        txBox = slide.shapes.add_textbox(left, top, width, height)
        tf = txBox.text_frame
        tf.text = f"{tipo} - {subtipo}"
        p = tf.paragraphs[0]
        p.font.size = Pt(24)
        p.font.bold = True
        p.alignment = 1  # Centrado
        
        # Insertar imagen manteniendo relación de aspecto panorámica
        # Slide PPTX estándar: 13.33" x 7.5"
        # Queremos que ocupe casi todo el ancho del slide
        
        from PIL import Image
        import io as io_module
        
        # Leer la imagen para obtener sus dimensiones reales
        img = Image.open(io_module.BytesIO(imagen_bytes))
        img_width_px, img_height_px = img.size
        aspect_ratio = img_width_px / img_height_px
        
        # Dimensiones objetivo: ancho casi completo del slide
        target_width = Inches(12.5)  # Ancho objetivo (dejando 0.4" de margen total)
        
        # Calcular altura manteniendo aspect ratio
        target_height = int(target_width / aspect_ratio)
        
        # Verificar que la altura no exceda el espacio disponible
        max_available_height = Inches(5.8)  # Altura máxima disponible
        if target_height > max_available_height:
            # Si es muy alta, limitar por altura y recalcular ancho
            target_height = max_available_height
            target_width = int(target_height * aspect_ratio)
        
        # Centrar horizontalmente
        slide_width = Inches(13.33)
        pic_left = int((slide_width - target_width) / 2)
        pic_top = Inches(1.2)
        
        pic = slide.shapes.add_picture(
            io.BytesIO(imagen_bytes),
            pic_left, pic_top,
            width=target_width,
            height=target_height
        )
    
    def _obtener_datos(self, config, componente):
        """Obtiene datos del controller directamente (sin pasar por la UI)."""
        print("=" * 60)
        print(f"[REPORTE] Obteniendo datos para: {componente}")
        print(f"[REPORTE] Proyecto ID: {config['idproyecto']}")
        
        # 1. Obtener TODOS los prismas del proyecto usando el Model directamente
        tabla_dinamica = f"prismas{config['idproyecto']}"
        print(f"[REPORTE] Tabla dinámica: {tabla_dinamica}")
        
        prismas_data = PrismaModel.mdlListarPrismasProyecto(config["idproyecto"])
        
        if not prismas_data:
            print("[REPORTE] ❌ No hay prismas en el proyecto")
            return None
        
        print(f"[REPORTE] Cantidad de prismas encontrados: {len(prismas_data)}")
        
        # Extraer nombres de prismas (índice 3 = nombre_prisma)
        nombres_prismas = [p[3] for p in prismas_data]
        print(f"[REPORTE] Nombres de prismas (primeros 5): {nombres_prismas[:5]}")
        
        # 2. Obtener el ID del componente
        id_componente = componente.get("id_componente")
        nombre_componente = "Componente Forzado"
        
        if not id_componente:
            # Si no viene forzado, buscamos uno que REALMENTE tenga prismas en instrumentacion
            from services.security.apis.conexiones.connection import Connection
            conn = None
            try:
                conn = Connection.connectionDB()
                cur = conn.cursor()
                cur.execute(f"""
                    SELECT TOP 1 c.id_componente, c.nombre_componente
                    FROM componentes c
                    INNER JOIN instrumentacion i ON c.id_componente = i.id_componente
                    WHERE c.id_proyecto = ? AND i.tipo_equipo = 'PRISMAS'
                    ORDER BY c.id_componente
                """, (config["idproyecto"],))
                row = cur.fetchone()
                if row:
                    id_componente = row[0]
                    nombre_componente = row[1]
                    print(f"[REPORTE] ✅ Componente con prismas encontrado: id={id_componente}, nombre={nombre_componente}")
                else:
                    print("[REPORTE] ⚠️ No hay componentes con prismas, usando fallback 1483")
                    id_componente = 1483
                    nombre_componente = "GENERAL"
            except Exception as e:
                print(f"[REPORTE] ❌ Error obteniendo componente: {e}")
                id_componente = 1483
                nombre_componente = "GENERAL"
            finally:
                if conn:
                    conn.close()
        else:
            print(f"[REPORTE] ✅ Usando componente forzado de la config: id={id_componente}")
            # Obtener el nombre para que quede bonito en el log
            from services.security.apis.conexiones.connection import Connection
            conn = None
            try:
                conn = Connection.connectionDB()
                cur = conn.cursor()
                cur.execute("SELECT nombre_componente FROM componentes WHERE id_componente = ?", (id_componente,))
                row = cur.fetchone()
                if row:
                    nombre_componente = row[0]
            except Exception as e:
                pass
            finally:
                if conn:
                    conn.close()
        
        # 3. Construir estructura esperada por ctrlDatosPrismasMarcados
        # Formato: [(componente_info, listaprismas)]
        # componente_info = (nombrecomponente, idcomponente, idproyecto)
        # listaprismas = [(nombre_prisma, id_equipo, nombre_tabla), ...]
        lista_equipos = [(nombre, None, tabla_dinamica) for nombre in nombres_prismas]
        componente_info = (nombre_componente, id_componente, config["idproyecto"])
        prismas_marcados = [(componente_info, lista_equipos)]
        
        print(f"[REPORTE] componente_info: {componente_info}")
        print(f"[REPORTE] lista_equipos (primeros 3): {lista_equipos[:3]}")
        
        # 4. Obtener datos usando el controller
        print(f"[REPORTE] Llamando a ctrlDatosPrismasMarcados con:")
        print(f"  - idproyecto: {config['idproyecto']}")
        print(f"  - tipografico: {componente['subtipo']}")
        print(f"  - fechaini: '{config['fecha_inicio']}' (tipo: {type(config['fecha_inicio'])})")
        print(f"  - fechafin: '{config['fecha_fin']}' (tipo: {type(config['fecha_fin'])})")
        print(f"  - prismas_marcados: {prismas_marcados}")
        datos = DesplazamientoController.ctrlDatosPrismasMarcados(
            config["idproyecto"],
            prismas_marcados,
            config["fecha_inicio"],
            config["fecha_fin"],
            componente["subtipo"],  # tipografico
            1,                       # tipomedida (metros)
            0,                       # filtrado
            "SPRO",                  # tipopromedio
            0                        # numeropromedio
        )
        
        print(f"[REPORTE] datos retornados: {len(datos) if datos else 0} registros")
        if datos:
            print(f"[REPORTE] Primer registro: {datos[0]}")
        print("=" * 60)
        
        return datos
    
    def _preparar_dataframe(self, datos, componente):
        """Convierte datos del controller al formato DataFrame esperado."""
        import pandas as pd
        
        # datos viene como lista de tuplas:
        # (id_instrumentacion, nombre_prisma, hora_prisma, horas, dias, tresD, tipo_equipo)
        df = pd.DataFrame(datos, columns=[
            'id_instrumentacion', 'nombre_prisma', 'hora_prisma',
            'horas', 'dias', 'tresD', 'tipo_equipo'
        ])
        
        # Renombrar columnas para procesar_grafica
        df = df.rename(columns={
            'id_instrumentacion': 'Instrumento',
            'nombre_prisma': 'Equipo',
            'hora_prisma': 'Fecha',
            'tresD': 'Lectura'
        })
        
        # Asegurar tipo de datos
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        df['Lectura'] = pd.to_numeric(df['Lectura'], errors='coerce')
        
        # Reordenar columnas según índices esperados
        df = df[['Instrumento', 'Equipo', 'dias', 'Fecha', 'Lectura']]
        
        return df

    def _renderizar_grafica(self, datos, config, componente):
        """Renderiza usando procesar_grafica() para fidelidad visual."""
        from PySide6.QtWidgets import QWidget
        from utils.shared.graficaDesplazamientoVelocidad import procesar_grafica
        import pandas as pd
        
        print(f"[REPORTE] Renderizando gráfica con {len(datos)} registros...")
        
        # 1. Calcular el rango real de fechas de los datos
        df_temp = pd.DataFrame(datos, columns=[
            'id_instrumentacion', 'nombre_prisma', 'hora_prisma',
            'horas', 'dias', 'tresD', 'tipo_equipo'
        ])
        df_temp['hora_prisma'] = pd.to_datetime(df_temp['hora_prisma'])
        
        fecha_real_inicio = df_temp['hora_prisma'].min()
        fecha_real_fin = df_temp['hora_prisma'].max()
        
        # Agregar un margen de 5 días a cada lado para que no se pegue a los bordes
        from datetime import timedelta
        fecha_inicio_ajustada = fecha_real_inicio - timedelta(days=5)
        fecha_fin_ajustada = fecha_real_fin + timedelta(days=5)
        
        print(f"[REPORTE] Rango real de datos: {fecha_real_inicio} a {fecha_real_fin}")
        print(f"[REPORTE] Rango ajustado para gráfica: {fecha_inicio_ajustada} a {fecha_fin_ajustada}")
        
        # 2. Crear widget temporal con formato panorámico 2.4:1
        # Similar a la aplicación real (más ancho que alto)
        widget_temporal = QWidget()
        widget_temporal.resize(2200, 900)  # Relación 2.44:1
        
        # 3. Preparar título según el tipo de gráfico
        tipo = componente["subtipo"]
        if tipo == "3DA":
            titulo = "Desplazamiento Acumulado 3D"
            labely = "Desplazamiento (m)"
        elif tipo == "3DI":
            titulo = "Desplazamiento Incremental 3D"
            labely = "Desplazamiento (m)"
        elif tipo == "2DA":
            titulo = "Desplazamiento Acumulado 2D"
            labely = "Desplazamiento (m)"
        else:
            titulo = f"Desplazamiento {tipo}"
            labely = "Desplazamiento (m)"
        
        # 4. Llamar a procesar_grafica con los datos CRUDOS y fechas ajustadas
        print(f"[REPORTE] Llamando a procesar_grafica...")
        
        procesar_grafica(
            widget=widget_temporal,
            labeltendencia=None,
            data=datos,
            idx_nombre=1,
            idx_fecha=2,
            idx_lectura=5,
            labelejex="Fechas",
            labelejey=labely,
            tipo=tipo,
            medida=1,
            tiempo="FECHA",
            titulo=titulo,
            idproyecto=config["idproyecto"],
            modulo="DESPLAZAMIENTO",
            pluviometro_data=None,
            equipostendencia=None,
            escala=None,
            fecha_inicio=fecha_inicio_ajustada,  # <-- Rango ajustado
            fecha_fin=fecha_fin_ajustada          # <-- Rango ajustado
        )
        
        print(f"[REPORTE] Gráfica renderizada, capturando imagen...")
        
        # 5. Ajustar márgenes de la figura para maximizar el área de la gráfica
        canvas = widget_temporal.mpl_canvas
        canvas.figure.subplots_adjust(
            left=0.06,    # Menor margen izquierdo
            right=0.97,   # Menor margen derecho
            top=0.90,     # Margen superior (para título)
            bottom=0.20   # Margen inferior (para fechas rotadas + leyenda)
        )
        
        # 6. Capturar imagen del canvas con alta calidad
        buf = io.BytesIO()
        canvas.figure.savefig(
            buf, 
            format='png', 
            dpi=200,
            bbox_inches='tight',
            pad_inches=0.1,
            facecolor='white',
            edgecolor='none'
        )
        buf.seek(0)
        
        # 7. Liberar memoria
        import matplotlib.pyplot as plt
        plt.close(canvas.figure)
        widget_temporal.deleteLater()
        
        print(f"[REPORTE] Imagen capturada: {len(buf.getvalue())} bytes")
        
        return buf.getvalue()
    def _agregar_slide_vacio(self, prs, titulo, mensaje):
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = titulo
        slide.placeholders[1].text = mensaje
    
    def _obtener_ruta_salida(self, config):
        carpeta = os.path.join(os.path.expanduser("~"), "Desktop", "InformesAutomaticos")
        os.makedirs(carpeta, exist_ok=True)
        fecha = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(carpeta, f"Informe_{fecha}.pptx")