from PySide6.QtWidgets import QTreeWidget
from PySide6.QtCore import Qt

GRUPOS = {
    "DESPLAZAMIENTO": ["Prismas"],
    "VELOCIDAD": ["Prismas"],
    "CELDAS": ["Celdas de Asentamiento"],
    # cuerda vibrante tiene prioridad sobre casagrande (igual que la vista)
    "PIEZOMETROS": ["Piezómetros Cuerda Vibrante", "Piezómetros Casagrande"],
}
GRUPO_PLUVIOMETRO = "Pluviómetros"


def _clase(modulo):
    from modules.datos.equiposDesplazamiento import EquiposDesplazamiento
    from modules.datos.equiposPiezometros import EquiposPiezometros
    from modules.datos.equiposCeldas import EquiposCeldas
    return {
        "DESPLAZAMIENTO": EquiposDesplazamiento,
        "VELOCIDAD": EquiposDesplazamiento,
        "PIEZOMETROS": EquiposPiezometros,
        "CELDAS": EquiposCeldas,
    }[modulo]


def _todos(item):
    yield item
    for i in range(item.childCount()):
        yield from _todos(item.child(i))


class ArbolFantasma:
    """Árboles QTreeWidget que nunca se muestran. Se usan para obtener la misma
    estructura `lista` que producen las vistas con obtener_todos_elementos_marcados."""

    def __init__(self, idproyecto, nombreproyecto):
        self.idproyecto = idproyecto
        self.nombreproyecto = nombreproyecto
        self._arboles = {}

    def _arbol(self, modulo):
        clase = _clase(modulo)
        if clase not in self._arboles:
            tree = QTreeWidget()
            clase.inicializar_lista_equipos(tree, self.idproyecto, self.nombreproyecto)
            self._arboles[clase] = tree
        return self._arboles[clase]

    def listar_componentes(self, modulo):
        """[(id_componente, nombre)] de los componentes que tienen equipos de este módulo."""
        tree = self._arbol(modulo)
        resultado = []
        for i in range(tree.topLevelItemCount()):
            top = tree.topLevelItem(i)
            nombres = {top.child(j).text(0) for j in range(top.childCount())}
            if nombres & set(GRUPOS[modulo]):
                resultado.append((top.text(2), top.text(0)))
        return resultado

    def lista_para(self, pedido):
        """Marca en el árbol el componente pedido y devuelve (lista, nombre_componente)."""
        modulo = pedido["modulo"]
        tree = self._arbol(modulo)
        clase = _clase(modulo)
        for i in range(tree.topLevelItemCount()):
            for it in _todos(tree.topLevelItem(i)):
                it.setCheckState(0, Qt.Unchecked)

        top = None
        for i in range(tree.topLevelItemCount()):
            cand = tree.topLevelItem(i)
            if cand.text(2) == str(pedido["id_componente"]):
                top = cand
                break
        if top is None:
            return None, None

        grupos = {top.child(j).text(0): top.child(j) for j in range(top.childCount())}
        grupo = next((grupos[n] for n in GRUPOS[modulo] if n in grupos), None)
        if grupo is None or grupo.childCount() == 0:
            return None, None

        top.setCheckState(0, Qt.Checked)
        grupo.setCheckState(0, Qt.Checked)
        for k in range(grupo.childCount()):
            grupo.child(k).setCheckState(0, Qt.Checked)   # las cotas (nietos) quedan sin marcar

        if pedido.get("pluviometro", True) and GRUPO_PLUVIOMETRO in grupos:
            gp = grupos[GRUPO_PLUVIOMETRO]
            if gp.childCount() > 0:
                gp.setCheckState(0, Qt.Checked)
                gp.child(0).setCheckState(0, Qt.Checked)   # solo un pluviómetro

        return clase.obtener_todos_elementos_marcados(tree), top.text(0)