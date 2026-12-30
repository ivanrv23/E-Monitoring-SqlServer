from PySide6.QtWidgets import QTreeWidget
from PySide6.QtCore import Qt

GRUPOS = {
    "DESPLAZAMIENTO": ["Prismas"],
    "VELOCIDAD": ["Prismas"],
    "CELDAS": ["Celdas de Asentamiento"],
    # cuerda vibrante tiene prioridad sobre casagrande (igual que la vista)
    "PIEZOMETROS": ["Piezómetros Cuerda Vibrante", "Piezómetros Casagrande"],
    # OJO: debe coincidir con el texto del grupo en el árbol de acelerógrafos
    # (la vista filtra por tipo[0] == "Acelerógrafos")
    "ACELEROGRAFOS": ["Acelerógrafos"],
    "INCLINOMETROS": ["Inclinómetros"],
    "TDR": ["TDR"],
    "ANALISIS": ["Prismas"],
}
GRUPO_PLUVIOMETRO = "Pluviómetros"

# Módulos que solo grafican un equipo a la vez: se lista un ítem por equipo,
# con id_componente = "<id_componente>|<nombre_equipo>"
POR_EQUIPO = {"ACELEROGRAFOS", "INCLINOMETROS", "TDR"}
COL_TIPO = 3
# Módulos donde tiene sentido agregar el pluviómetro
CON_PLUVIOMETRO = {"DESPLAZAMIENTO", "VELOCIDAD", "CELDAS", "PIEZOMETROS"}


def _clase(modulo):
    from modules.datos.equiposDesplazamiento import EquiposDesplazamiento
    from modules.datos.equiposPiezometros import EquiposPiezometros
    from modules.datos.equiposCeldas import EquiposCeldas
    from modules.datos.equiposAcelerografos import EquiposAcelerografos
    from modules.datos.equiposInclinometros import EquiposInclinometros
    from modules.datos.equiposSondajestdr import EquiposSondajestdr
    return {
        "DESPLAZAMIENTO": EquiposDesplazamiento,
        "VELOCIDAD": EquiposDesplazamiento,
        "PIEZOMETROS": EquiposPiezometros,
        "CELDAS": EquiposCeldas,
        "ACELEROGRAFOS": EquiposAcelerografos,
        "INCLINOMETROS": EquiposInclinometros,
        "TDR": EquiposSondajestdr,
        "ANALISIS": EquiposDesplazamiento,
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
        """[(id_componente, nombre, [equipos])]. 'equipos' va vacío salvo en los módulos POR_EQUIPO."""
        tree = self._arbol(modulo)
        resultado = []
        for i in range(tree.topLevelItemCount()):
            top = tree.topLevelItem(i)
            grupos = {top.child(j).text(0): top.child(j) for j in range(top.childCount())}
            if not (set(grupos) & set(GRUPOS[modulo])):
                continue
            equipos = []
            if modulo in POR_EQUIPO:
                grupo = next(grupos[n] for n in GRUPOS[modulo] if n in grupos)
                equipos = [(grupo.child(k).text(0), grupo.child(k).text(COL_TIPO))
                       for k in range(grupo.childCount())]
            resultado.append((top.text(2), top.text(0), equipos))
        return resultado

    def listar_equipos(self, modulo, idc):
        """(nombre_componente, [códigos]) de un componente."""
        tree = self._arbol(modulo)
        for i in range(tree.topLevelItemCount()):
            top = tree.topLevelItem(i)
            if top.text(2) != str(idc):
                continue
            codigos = []
            for j in range(top.childCount()):
                grupo = top.child(j)
                if grupo.text(0) in GRUPOS[modulo]:
                    codigos += [grupo.child(k).text(0) for k in range(grupo.childCount())]
            return top.text(0), codigos
        return "", []
    
    def lista_para(self, pedido):
        """Marca en el árbol el componente pedido y devuelve (lista, nombre_componente)."""
        modulo = pedido["modulo"]
        tree = self._arbol(modulo)
        clase = _clase(modulo)
        for i in range(tree.topLevelItemCount()):
            for it in _todos(tree.topLevelItem(i)):
                it.setCheckState(0, Qt.Unchecked)

        idc, _, equipo = str(pedido["id_componente"]).partition("|")
        top = None
        for i in range(tree.topLevelItemCount()):
            cand = tree.topLevelItem(i)
            if cand.text(2) == idc:
                top = cand
                break
        if top is None:
            return None, None

        grupos = {top.child(j).text(0): top.child(j) for j in range(top.childCount())}
        grupo = next((grupos[n] for n in GRUPOS[modulo] if n in grupos), None)
        if grupo is None or grupo.childCount() == 0:
            return None, None

        hijos = [grupo.child(k) for k in range(grupo.childCount())]
        if equipo:
            hijos = [h for h in hijos if h.text(0) == equipo]
            if not hijos:
                return None, None

        top.setCheckState(0, Qt.Checked)
        grupo.setCheckState(0, Qt.Checked)
        for h in hijos:
            h.setCheckState(0, Qt.Checked)   # las cotas (nietos) quedan sin marcar

        if modulo in CON_PLUVIOMETRO and pedido.get("pluviometro", True) and GRUPO_PLUVIOMETRO in grupos:
            gp = grupos[GRUPO_PLUVIOMETRO]
            if gp.childCount() > 0:
                gp.setCheckState(0, Qt.Checked)
                gp.child(0).setCheckState(0, Qt.Checked)   # solo un pluviómetro

        nombre = f"{top.text(0)} – {equipo}" if equipo else top.text(0)
        return clase.obtener_todos_elementos_marcados(tree), nombre