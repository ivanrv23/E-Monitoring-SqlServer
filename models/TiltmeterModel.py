from services.security.apis.conexiones.connection import Connection


class TiltmeterModel:

    @staticmethod
    def _consultar(sql, params=()):
        conn = None
        try:
            conn = Connection.connectionDB()
            cur = conn.cursor()
            cur.execute(sql, params)
            return [tuple(r) for r in cur.fetchall()]
        except Exception as e:
            print("Error al consultar tiltmeter:", e)
            return []
        finally:
            if conn:
                conn.close()

    @staticmethod
    def mdlGuardarEquipo(proyecto, data):
        """data = [nombre, este, norte, elevacion, azimut, idcomponente, estado]"""
        nombre, este, norte, elevacion, azimut, idcomponente, estado = data
        conn = None
        try:
            conn = Connection.connectionDB()
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM instrumentacion WHERE nombre_equipo = ? AND id_componente = ?;",
                        (nombre, idcomponente))
            if cur.fetchone():
                return "NO"
            cur.execute("""INSERT INTO tiltmeter (id_proyecto, nombre_tiltmeter, este_tiltmeter,
                norte_tiltmeter, elevacion_tiltmeter, azimut_tiltmeter, estado_tiltmeter)
                OUTPUT INSERTED.id_tiltmeter VALUES (?, ?, ?, ?, ?, ?, ?);""",
                        (proyecto, nombre, este, norte, elevacion, azimut, estado))
            idequipo = cur.fetchone()[0]
            cur.execute("""INSERT INTO instrumentacion (id_componente, tipo_equipo, nombre_equipo,
                id_equipo, tabla_equipo, estado_instrumentacion) VALUES (?, 'TILTMETER', ?, ?, 'tiltmeter', ?);""",
                        (idcomponente, nombre, idequipo, estado))
            conn.commit()
            return True
        except Exception as e:
            print("Error al guardar tiltmeter:", e)
            if conn:
                conn.rollback()
            return False
        finally:
            if conn:
                conn.close()

    @staticmethod
    def mdlListarEquipos(proyecto):
        return TiltmeterModel._consultar("""SELECT c.nombre_componente, c.id_componente,
            i.id_instrumentacion, i.nombre_equipo, i.id_equipo
            FROM instrumentacion i INNER JOIN componentes c ON i.id_componente = c.id_componente
            WHERE c.id_proyecto = ? AND i.tipo_equipo = 'TILTMETER'
            ORDER BY c.nombre_componente, i.nombre_equipo;""", (proyecto,))

    @staticmethod
    def _ejecutar(sql, params=()):
        conn = None
        try:
            conn = Connection.connectionDB()
            conn.cursor().execute(sql, params)
            conn.commit()
            return True
        except Exception as e:
            print("Error en tiltmeter:", e)
            if conn:
                conn.rollback()
            return False
        finally:
            if conn:
                conn.close()

    @staticmethod
    def _tabla(proyecto):
        """Crea la tabla y la columna de estado si no existen."""
        tabla = f"tiltmeter_detalle{int(proyecto)}"
        TiltmeterModel._ejecutar(f"""IF OBJECT_ID('{tabla}', 'U') IS NULL
            CREATE TABLE {tabla} (
                id_detalle INT IDENTITY(1,1) PRIMARY KEY,
                id_tiltmeter INT NOT NULL,
                fecha_detalle DATETIME2(0) NOT NULL,
                eje_x DECIMAL(18,6) NOT NULL,
                eje_y DECIMAL(18,6) NOT NULL,
                temperatura DECIMAL(9,3) NULL);""")
        TiltmeterModel._ejecutar(f"""IF COL_LENGTH('{tabla}', 'estado_detalle') IS NULL
            ALTER TABLE {tabla} ADD estado_detalle INT NOT NULL DEFAULT 1;""")
        return tabla

    @staticmethod
    def mdlObtenerLecturas(proyecto, idinstrumento):
        tabla = TiltmeterModel._tabla(proyecto)
        return TiltmeterModel._consultar(f"""SELECT d.fecha_detalle, d.eje_x, d.eje_y, d.temperatura
            FROM {tabla} d INNER JOIN instrumentacion i ON d.id_tiltmeter = i.id_equipo
            WHERE i.id_instrumentacion = ? AND i.tipo_equipo = 'TILTMETER'
                AND d.estado_detalle = 1
            ORDER BY d.fecha_detalle;""", (idinstrumento,))

    @staticmethod
    def mdlGuardarLecturas(proyecto, idtiltmeter, filas):
        """filas = [(fecha_hora, eje_x, eje_y, temperatura)]"""
        tabla = TiltmeterModel._tabla(proyecto)
        conn = None
        try:
            conn = Connection.connectionDB()
            cur = conn.cursor()
            cur.execute(f"SELECT fecha_detalle FROM {tabla} WHERE id_tiltmeter = ?;", (idtiltmeter,))
            existentes = {str(r[0])[:19] for r in cur.fetchall()}
            nuevas = []
            for fecha, x, y, temp in filas:
                if fecha not in existentes:
                    existentes.add(fecha)
                    nuevas.append((idtiltmeter, fecha, x, y, temp))
            if nuevas:
                cur.executemany(f"""INSERT INTO {tabla} (id_tiltmeter, fecha_detalle, eje_x, eje_y,
                    temperatura) VALUES (?, ?, ?, ?, ?);""", nuevas)
            conn.commit()
            return len(nuevas)
        except Exception as e:
            print("Error al guardar lecturas tiltmeter:", e)
            if conn:
                conn.rollback()
            return None
        finally:
            if conn:
                conn.close()

    @staticmethod
    def mdlDataTabla(proyecto, ids):
        tabla = TiltmeterModel._tabla(proyecto)
        marcas = ",".join("?" * len(ids))
        return TiltmeterModel._consultar(f"""SELECT 'TILTMETER', t.nombre_tiltmeter,
                d.fecha_detalle, d.eje_x, d.eje_y, d.temperatura,
                CASE d.estado_detalle WHEN 1 THEN 'Activo' ELSE 'Omitido' END, d.id_detalle
            FROM {tabla} d INNER JOIN tiltmeter t ON d.id_tiltmeter = t.id_tiltmeter
            WHERE d.id_tiltmeter IN ({marcas})
            ORDER BY t.nombre_tiltmeter, d.fecha_detalle;""", tuple(ids))

    @staticmethod
    def mdlObtenerLectura(proyecto, iddetalle):
        tabla = TiltmeterModel._tabla(proyecto)
        filas = TiltmeterModel._consultar(f"""SELECT fecha_detalle, eje_x, eje_y, temperatura,
            estado_detalle FROM {tabla} WHERE id_detalle = ?;""", (iddetalle,))
        return filas[0] if filas else None

    @staticmethod
    def mdlActualizarLectura(proyecto, data):
        """data = [fecha, eje_x, eje_y, temperatura, estado, iddetalle]"""
        tabla = TiltmeterModel._tabla(proyecto)
        return TiltmeterModel._ejecutar(f"""UPDATE {tabla} SET fecha_detalle = ?, eje_x = ?,
            eje_y = ?, temperatura = ?, estado_detalle = ? WHERE id_detalle = ?;""", tuple(data))

    @staticmethod
    def mdlCambiarEstado(proyecto, ids):
        tabla = TiltmeterModel._tabla(proyecto)
        marcas = ",".join("?" * len(ids))
        return TiltmeterModel._ejecutar(f"""UPDATE {tabla} SET estado_detalle = 1 - estado_detalle
            WHERE id_detalle IN ({marcas});""", tuple(ids))

    @staticmethod
    def mdlEliminarLecturas(proyecto, ids):
        tabla = TiltmeterModel._tabla(proyecto)
        marcas = ",".join("?" * len(ids))
        return TiltmeterModel._ejecutar(
            f"DELETE FROM {tabla} WHERE id_detalle IN ({marcas});", tuple(ids))

    @staticmethod
    def mdlObtenerEquipo(idinstrumento):
        filas = TiltmeterModel._consultar("""SELECT t.id_tiltmeter, t.nombre_tiltmeter,
                t.este_tiltmeter, t.norte_tiltmeter, t.elevacion_tiltmeter,
                t.azimut_tiltmeter, t.estado_tiltmeter
            FROM instrumentacion i INNER JOIN tiltmeter t ON i.id_equipo = t.id_tiltmeter
            WHERE i.id_instrumentacion = ? AND i.tipo_equipo = 'TILTMETER';""", (idinstrumento,))
        return filas[0] if filas else None

    @staticmethod
    def mdlActualizarEquipo(idinstrumento, idequipo, data):
        """data = [nombre, este, norte, elevacion, azimut, idcomponente, estado]"""
        nombre, este, norte, elevacion, azimut, idcomponente, estado = data
        if TiltmeterModel._consultar("""SELECT 1 FROM instrumentacion WHERE nombre_equipo = ?
                AND id_componente = ? AND id_instrumentacion <> ?;""",
                (nombre, idcomponente, idinstrumento)):
            return "NO"
        # Las dos tablas se actualizan juntas
        return TiltmeterModel._ejecutar("""SET XACT_ABORT ON;
            UPDATE tiltmeter SET nombre_tiltmeter = ?, este_tiltmeter = ?, norte_tiltmeter = ?,
                elevacion_tiltmeter = ?, azimut_tiltmeter = ?, estado_tiltmeter = ?
                WHERE id_tiltmeter = ?;
            UPDATE instrumentacion SET nombre_equipo = ?, id_componente = ?,
                estado_instrumentacion = ? WHERE id_instrumentacion = ?;""",
            (nombre, este, norte, elevacion, azimut, estado, idequipo,
             nombre, idcomponente, estado, idinstrumento))

    @staticmethod
    def mdlEliminarEquipo(proyecto, idinstrumento, idequipo):
        tabla = TiltmeterModel._tabla(proyecto)
        return TiltmeterModel._ejecutar(f"""SET XACT_ABORT ON;
            DELETE FROM {tabla} WHERE id_tiltmeter = ?;
            DELETE FROM instrumentacion WHERE id_instrumentacion = ?;
            DELETE FROM tiltmeter WHERE id_tiltmeter = ?;""",
            (idequipo, idinstrumento, idequipo))