from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTreeWidgetItem, QMenu
from controllers.TiltmeterController import TiltmeterController


class EquiposTiltmeter:

    @staticmethod
    def inicializar_lista_equipos(tree, idproyecto, nombreproyecto):
        tree.clear()
        grupos = {}
        for compo, idcompo, idinstru, nombre, _ in TiltmeterController.ctrlListarEquipos(idproyecto):
            if idcompo not in grupos:
                grupo = QTreeWidgetItem(tree, [compo])
                grupo.setData(0, Qt.UserRole, (compo, idcompo, idproyecto))
                grupo.setCheckState(0, Qt.Unchecked)
                grupo.setExpanded(True)
                grupos[idcompo] = grupo
            item = QTreeWidgetItem(grupos[idcompo], [nombre])
            item.setData(0, Qt.UserRole, (nombre, idinstru))
            item.setCheckState(0, Qt.Unchecked)

    @staticmethod
    def _grupos(tree):
        return [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]

    @staticmethod
    def _hijos(grupo):
        return [grupo.child(i) for i in range(grupo.childCount())]

    @staticmethod
    def obtener_todos_elementos_marcados(tree):
        marcados = {}
        for grupo in EquiposTiltmeter._grupos(tree):
            equipos = [h.data(0, Qt.UserRole) for h in EquiposTiltmeter._hijos(grupo)
                       if h.checkState(0) == Qt.Checked]
            if equipos:
                marcados[grupo.data(0, Qt.UserRole)] = {("TILTMETER",): equipos}
        return marcados

    @staticmethod
    def validarMarcadoCheckbox(item, column, tree, graficar):
        padre = item.parent()
        if padre is None:
            for hijo in EquiposTiltmeter._hijos(item):
                hijo.setCheckState(0, item.checkState(0))
        else:
            estados = {h.checkState(0) for h in EquiposTiltmeter._hijos(padre)}
            padre.setCheckState(0, estados.pop() if len(estados) == 1 else Qt.PartiallyChecked)
        graficar()

    @staticmethod
    def validarOpcionesMenuCheckbox(point, tree, graficar, reiniciar):
        menu = QMenu()
        todos = menu.addAction("Marcar todos")
        ninguno = menu.addAction("Desmarcar todos")
        elegido = menu.exec(tree.viewport().mapToGlobal(point))
        if elegido in (todos, ninguno):
            estado = Qt.Checked if elegido == todos else Qt.Unchecked
            for grupo in EquiposTiltmeter._grupos(tree):
                grupo.setCheckState(0, estado)
                for hijo in EquiposTiltmeter._hijos(grupo):
                    hijo.setCheckState(0, estado)
            graficar()

    @staticmethod
    def filtrarArbolPorTexto(tree, texto):
        texto = texto.lower().strip()
        for grupo in EquiposTiltmeter._grupos(tree):
            visibles = 0
            for hijo in EquiposTiltmeter._hijos(grupo):
                ver = texto in hijo.text(0).lower()
                hijo.setHidden(not ver)
                visibles += ver
            grupo.setHidden(bool(texto) and not visibles)
