import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QLabel
from matplotlib.figure import Figure
from matplotlib.ticker import FormatStrFormatter, MultipleLocator
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.dates import DateFormatter

class GraficarTiltmeter:
    ejes = None
    ejes_x = False

    @staticmethod
    def limpiar(widget):
        layout = widget.layout()
        if layout is None:
            layout = QVBoxLayout(widget)
        while layout.count():
            hijo = layout.takeAt(0).widget()
            if hijo:
                hijo.deleteLater()
        return layout

    @staticmethod
    def mensaje(widget, texto):
        layout = GraficarTiltmeter.limpiar(widget)
        etiqueta = QLabel(texto)
        etiqueta.setAlignment(Qt.AlignCenter)
        layout.addWidget(etiqueta)

    @staticmethod
    def _mostrar(widget, figura):
        layout = GraficarTiltmeter.limpiar(widget)
        if GraficarTiltmeter.ejes:
            v = GraficarTiltmeter.ejes
            for ax in figura.axes:
                limites = [(ax.yaxis, ax.set_ylim, v[4:])]
                if GraficarTiltmeter.ejes_x:
                    limites.append((ax.xaxis, ax.set_xlim, v[:4]))
                for eje, fijar, (minimo, maximo, principal, secundario) in limites:
                    if maximo > minimo:
                        fijar(minimo, maximo)
                    if principal > 0:
                        eje.set_major_locator(MultipleLocator(principal))
                    if secundario > 0:
                        eje.set_minor_locator(MultipleLocator(secundario))
        lienzo = FigureCanvasQTAgg(figura)
        GraficarTiltmeter._leyenda_interactiva(figura, lienzo)
        layout.addWidget(lienzo)
        layout.addWidget(NavigationToolbar2QT(lienzo, widget))

    @staticmethod
    def _leyenda_interactiva(figura, lienzo):
        """Al hacer clic en la leyenda se oculta o muestra la serie."""
        leyenda = figura.legends[0] if figura.legends else figura.axes[0].get_legend()
        if leyenda is None:
            return

        controles = {}
        pares = zip(leyenda.get_lines(), leyenda.get_texts())
        for i, (icono, texto) in enumerate(pares):
            lineas = [ax.lines[i] for ax in figura.axes]
            for elemento in (icono, texto):
                elemento.set_picker(8)
                controles[elemento] = (lineas, icono, texto)

        def al_hacer_clic(evento):
            if evento.artist not in controles:
                return
            lineas, icono, texto = controles[evento.artist]
            visible = not lineas[0].get_visible()
            for linea in lineas:
                linea.set_visible(visible)
            # La leyenda queda atenuada cuando la serie está oculta
            icono.set_alpha(1.0 if visible else 0.25)
            texto.set_alpha(1.0 if visible else 0.25)
            lienzo.draw_idle()

        lienzo.mpl_connect("pick_event", al_hacer_clic)

    @staticmethod
    def graficar_xy(widget, series, unidad):
        """Grafica los valores de Inclinación X e Y tal como vienen, sin cálculos."""
        figura = Figure(layout="constrained")
        ax = figura.add_subplot()
        for serie in series:
            ax.plot(serie["A"], serie["B"], marker="o", markersize=3,
                    linewidth=1, label=serie["nombre"])
        ax.set_title("Gráfico Tiltmeter Inclinación X / Inclinación Y", fontsize=10)
        ax.set_xlabel(f"Inclinación X ({unidad})")
        ax.set_ylabel(f"Inclinación Y ({unidad})")
        ax.xaxis.set_major_formatter(FormatStrFormatter("%.5f"))
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.5f"))
        ax.tick_params(axis="x", labelrotation=90)
        ax.grid(True, linestyle="--", linewidth=0.5)
        ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
        GraficarTiltmeter._mostrar(widget, figura)

    @staticmethod
    def graficar_variacion(widget, series, unidad):
        """Variación respecto a la primera lectura: X continua, Y discontinua."""
        figura = Figure(layout="constrained")
        ax = figura.add_subplot()
        maximo = 0.1
        for serie in series:
            fechas = pd.to_datetime(serie["fechas"])
            x = [v - serie["A"][0] for v in serie["A"]]
            y = [v - serie["B"][0] for v in serie["B"]]
            linea, = ax.plot(fechas, x, linewidth=1.5, label=f'{serie["nombre"]} - X')
            ax.plot(fechas, y, linewidth=1.5, linestyle="--",
                    color=linea.get_color(), label=f'{serie["nombre"]} - Y')
            maximo = max(maximo, *(abs(v) * 1.1 for v in x + y))
        ax.set_ylim(-maximo, maximo)
        ax.set_xlabel("Tiempo")
        ax.set_ylabel(f"Variación angular ({unidad})")
        ax.xaxis.set_major_formatter(DateFormatter("%d/%m"))
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.3f"))
        figura.legend(loc="outside lower center", ncols=5, frameon=False)
        GraficarTiltmeter._mostrar(widget, figura)

    @staticmethod
    def graficar_temperatura(widget, series):
        """Temperatura de cada tiltmeter en función de la fecha."""
        figura = Figure(layout="constrained")
        ax = figura.add_subplot()
        for serie in series:
            fechas = pd.to_datetime(serie["fechas"])
            ax.plot(fechas, serie["T"], marker="o", label=serie["nombre"])
        ax.set_title("Temperatura Tiltmeter", fontsize=10)
        ax.set_xlabel("Fechas")
        ax.set_ylabel("Temperatura (°C)")
        ax.xaxis.set_major_formatter(DateFormatter("%d/%m/%Y"))
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.5f"))
        ax.tick_params(axis="x", labelrotation=90)
        ax.grid(True, linestyle="--", linewidth=0.5)
        figura.legend(loc="outside lower center", ncols=4, frameon=False)
        GraficarTiltmeter._mostrar(widget, figura)