import os
import re
import shutil
from utils.common.rutasarchivos import resource_path
from models.AcelerografoModel import AcelerografoModel
from utils.common.metodosGenerales import MetodosGenerales

class AcelerografoController:    
    
    def ctrlObtenerFechasRango(proyectoid):
        tabla = f"acelerografo_detalle{proyectoid}"
        fecha = AcelerografoModel.mdlObtenerFechaMaximaAcelerografos(tabla)
        if fecha:
            if fecha[0]:
                fechamax = fecha[0]
                fechamin = MetodosGenerales.obtenerFechasRangoUnyear(fechamax, 30)
                return fechamin, fechamax
            else:
                fechamin, fechamax = MetodosGenerales.obtenerRangoFechas(365)
                return fechamin, fechamax
        else:
            fechamin, fechamax = MetodosGenerales.obtenerRangoFechas(365)
            return fechamin, fechamax

    def ctrlCambiarEstadoLecturaAcelerografo(tablasql, iddetalle):
        respuesta = AcelerografoModel.mdlCambiarEstadoLecturaAcelerografo(tablasql, iddetalle)
        return respuesta
    
    def ctrlListarAcelerografosProyecto(idproyecto, aceleromarcados):
        acelerografos = []
        for componente, listaaceleros in aceleromarcados:
            nombrecomponente, idcomponente, idproyec = componente
            for acelero in listaaceleros:
                nombreacelero, idinstru, idacelero = acelero
                infoacelero = AcelerografoModel.mdlListarAcelerografoProyecto(idproyecto, idcomponente, idacelero)
                if infoacelero:
                    acelerografos.append(infoacelero)
        return acelerografos
    
    def ctrlObtenerMagnitud(idproyecto, aceleromarcados, incluir_ejes=False):
        data = []
        tabla = f"acelerografo_detalle{idproyecto}"
        for componente, listaacelero in aceleromarcados:
            nombrecomponente, idcomponente, idproy = componente
            acelerografos = [acelero[1] for acelero in listaacelero]
            respuesta = AcelerografoModel.mdlObtenerMagnitud(tabla, idcomponente, acelerografos, incluir_ejes=incluir_ejes)
            if respuesta:
                data.extend(respuesta)
        return data
    
    def ctrlObtenerMagnitudFechas(idproyecto, aceleromarcados, fechaini, fechafin, incluir_ejes=False):
        data = []
        tabla = f"acelerografo_detalle{idproyecto}"
        for componente, listaacelero in aceleromarcados:
            nombrecomponente, idcomponente, idproy = componente
            acelerografos = [acelero[1] for acelero in listaacelero]
            respuesta = AcelerografoModel.mdlObtenerMagnitudFechas(tabla, idcomponente, acelerografos, fechaini, fechafin, incluir_ejes=incluir_ejes)
            if respuesta:
                data.extend(respuesta)
        return data
    
    def ctrlActualizarLecturaAcelerografo(tabla, datos, idproyecto, username, nombres):
        respuesta = AcelerografoModel.mdlActualizarLecturaAcelerografo(tabla, datos, idproyecto, username, nombres)
        return respuesta
    
    def ctrlEliminarLecturaAcelerografo(tabla, idacelero, idproyecto, username, nombres):
        respuesta = AcelerografoModel.mdlEliminarLecturaAcelerografo(tabla, idacelero, idproyecto, username, nombres)
        return respuesta
    
    def ctrlEliminarLecturasBloqueAcelerografo(tabla, iddetalles, idproyecto, username, nombres):
        respuesta = AcelerografoModel.mdlEliminarLecturasBloqueAcelerografo(tabla, iddetalles, idproyecto, username, nombres)
        return respuesta
    
    def ctrlComprobarExisteNombreAcelerografo(proyectoid, nombre):
        respuesta, info = AcelerografoModel.mdlComprobarExisteNombreAcelerografo(proyectoid, nombre)
        return respuesta, info
    
    def ctrlRegistrarAcelerografo(proyecto_id, datos):
        respuesta, id_acelerografo = AcelerografoModel.mdlRegistrarAcelerografo(proyecto_id, datos)
        return respuesta, id_acelerografo
    
    def ctrlRegistrarFormatoAcelerografo(proyecto, data):
        respuesta = AcelerografoModel.mdlRegistrarFormatoAcelerografo(proyecto, data)
        return respuesta
    
    def ctrlObtenerAcelerografos(proyectoid):
        data = AcelerografoModel.mdlObtenerAcelerografos(proyectoid)
        return data
    
    def ctrlRegistrarDataAcelerografo(proyectoid, datos):
        unique_data = {(item[1], item[2]): item for item in datos}
        datalimpia = list(unique_data.values())
        respuesta = AcelerografoModel.mdlRegistrarDataAcelerografo(proyectoid, datalimpia)
        return respuesta
    
    def ctrlCambiarComponenteAcelerografos(idcomponente, nuevocomponente):
        respuesta = AcelerografoModel.mdlCambiarComponenteAcelerografos(idcomponente, nuevocomponente)
        return respuesta
    
    def ctrlEliminarAcelerografos(idcomponente):
        respuesta = AcelerografoModel.mdlEliminarAcelerografos(idcomponente)
        return respuesta
    
    def ctrlEliminarDataAcelerografos(idproyecto, datos):
        tabla = f"acelerografo_detalle{idproyecto}"
        sismos = [dato[4] for dato in datos]
        respuesta = AcelerografoModel.mdlEliminarDataAcelerografos(tabla, sismos)
        return respuesta
    
    def ctrlObtenerInfoAcelerografo(idinstrumento):
        respuesta = AcelerografoModel.mdlObtenerInfoAcelerografo(idinstrumento)
        return respuesta
    
    def ctrlActualizarAcelerografo(datos, data):
        respuesta = AcelerografoModel.mdlActualizarAcelerografo(datos, data)
        return respuesta
    
    def ctrlEliminarAcelerografo(idinstrumento):
        respuesta = AcelerografoModel.mdlEliminarAcelerografo(idinstrumento)
        return respuesta
    
    def ctrlEliminarAcelerografoData(idproyecto, dato):
        tabla = f"acelerografo_detalle{idproyecto}"
        respuesta = AcelerografoModel.mdlEliminarAcelerografoData(tabla, dato[4])
        return respuesta
    
    def ctrlObtenerUmbralesAcelerografoComponente(idproyecto, idcomponente, tipo):
        respuesta = AcelerografoModel.mdlObtenerUmbralesAcelerografoComponente(idproyecto, idcomponente, tipo)
        return respuesta
    
    def ctrlTraerDataAcelerografo(idacelero):
        respuesta = AcelerografoModel.mdlTraerDataAcelerografo(idacelero)
        return respuesta
    
    def ctrlCambiarAcelerografoComponente(idinstrumento, idcomponente):
        respuesta = AcelerografoModel.mdlCambiarAcelerografoComponente(idinstrumento, idcomponente)
        return respuesta

    @staticmethod
    def ctrlObtenerRutaLecturaAcelerografo(tablasql, iddetalle):
        return AcelerografoModel.mdlObtenerRutaLecturaAcelerografo(tablasql, iddetalle)

    @staticmethod
    def _base_proyecto():
        return os.path.dirname(resource_path('resources'))

    @staticmethod
    def ctrlObtenerRutaAcelerografoPorFecha(proyecto_id, id_acelerografo, fecha_ini, fecha_fin):
        return AcelerografoModel.mdlObtenerRutaAcelerografoPorFecha(proyecto_id, id_acelerografo, fecha_ini, fecha_fin)

    @staticmethod
    def ctrlRenombrarCarpetaXML(proyecto_id, nombre_antiguo, nombre_nuevo):
        """Si se renombra un acelerógrafo, mueve su carpeta XML al nombre nuevo."""
        ant = AcelerografoController.ctrlRutaCarpetaAcelerografo(proyecto_id, "XML", nombre_antiguo, crear=False)
        nue = AcelerografoController.ctrlRutaCarpetaAcelerografo(proyecto_id, "XML", nombre_nuevo, crear=False)
        if os.path.isdir(ant) and not os.path.exists(nue):
            os.makedirs(os.path.dirname(nue), exist_ok=True)
            shutil.move(ant, nue)

    @staticmethod
    def ctrlEliminarCarpetasAcelerografo(proyecto_id, id_acelerografo, nombre):
        """Borra la carpeta vieja (por id) y las nuevas (XML y FTP-API, por nombre)."""
        rutas = [os.path.join(resource_path('resources'), 'workspace', 'ACELEROGRAFOS',
                              f'proyecto{proyecto_id}', str(id_acelerografo))]
        for tipo in ("XML", "FTP_API"):
            rutas.append(AcelerografoController.ctrlRutaCarpetaAcelerografo(
                proyecto_id, tipo, nombre, crear=False))
        for ruta in rutas:
            if os.path.isdir(ruta):
                shutil.rmtree(ruta, ignore_errors=True)

    @staticmethod
    def ctrlRutaCarpetaAcelerografo(proyecto_id, tipo, nombre_acelerografo, crear=True):
        """
        <proyecto>/resources/workspace/proyecto{id}/Acelerografos/{XML|FTP-API}/{nombre}
        tipo: 'XML' o 'FTP_API' (como está en la BD)
        crear=False: solo calcula la ruta, no crea carpetas (para lectura).
        """
        subcarpeta = "FTP-API" if tipo == "FTP_API" else "XML"
        nombre_limpio = re.sub(r'[<>:"/\\|?*]', "_", str(nombre_acelerografo)).strip() or "SIN_NOMBRE"
        ruta = os.path.join(
            AcelerografoController._base_proyecto(),
            "resources", "workspace", f"proyecto{proyecto_id}",
            "Acelerografos", subcarpeta, nombre_limpio
        )
        if crear:
            os.makedirs(ruta, exist_ok=True)
        return ruta
    
    @staticmethod
    def ctrlRutaARelativa(ruta):
        """C:\\laragon\\www\\App\\resources\\workspace\\x -> resources/workspace/x"""
        ruta = (ruta or "").strip()
        if not ruta or ruta.lower().startswith(("http://", "https://")):
            return ruta
        try:
            rel = os.path.relpath(os.path.normpath(ruta), AcelerografoController._base_proyecto())
        except ValueError:          # está en otro disco
            return ruta
        if rel.startswith("..") or os.path.isabs(rel):
            return ruta             # fuera del proyecto: se queda completa
        return rel.replace("\\", "/")

    @staticmethod
    def ctrlRutaAAbsoluta(ruta):
        """resources/workspace/x -> ruta completa usable por os.path"""
        ruta = (ruta or "").strip()
        if not ruta or ruta.lower().startswith(("http://", "https://")) or os.path.isabs(ruta):
            return ruta
        return os.path.normpath(os.path.join(AcelerografoController._base_proyecto(), ruta))

    @staticmethod
    def ctrlActualizarRutaLecturaAcelerografo(tablasql, iddetalle, ruta):
        ruta = AcelerografoController.ctrlRutaARelativa(ruta)
        return AcelerografoModel.mdlActualizarRutaLecturaAcelerografo(tablasql, iddetalle, ruta)

    @staticmethod
    def ctrlObtenerRutasAcelerografo(proyecto_id, id_acelerografo):
        return AcelerografoModel.mdlObtenerRutasAcelerografo(proyecto_id, id_acelerografo)

    @staticmethod
    def ctrlObtenerUltimaRutaAcelerografo(proyecto_id, id_acelerografo):
        return AcelerografoModel.mdlObtenerUltimaRutaAcelerografo(proyecto_id, id_acelerografo)

    @staticmethod
    def ctrlObtenerUltimoRegistroRutaAcelerografo(proyecto_id, id_acelerografo):
        return AcelerografoModel.mdlObtenerUltimoRegistroRutaAcelerografo(proyecto_id, id_acelerografo)