import io
from datetime import datetime
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN
from pptx.dml.color import RGBColor

ANCHO_SLIDE, ALTO_SLIDE = 13.333, 7.5


def _texto(slide, x, y, w, h, texto, size, bold=False, color=(0x22, 0x22, 0x22), align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = texto
    p.alignment = align
    p.font.size = Pt(size)
    p.font.bold = bold
    p.font.color.rgb = RGBColor(*color)
    return tb


def construir_pptx(slides, nombre_proyecto):
    """slides: lista de dicts {png, encabezado, periodo}"""
    prs = Presentation()
    prs.slide_width = Inches(ANCHO_SLIDE)
    prs.slide_height = Inches(ALTO_SLIDE)
    blank = prs.slide_layouts[6]

    portada = prs.slides.add_slide(blank)
    _texto(portada, 0.8, 2.4, 11.7, 1.2, "Informe de Instrumentación Geotécnica", 40, True,
           align=PP_ALIGN.CENTER)
    _texto(portada, 0.8, 3.7, 11.7, 0.8, nombre_proyecto, 26, align=PP_ALIGN.CENTER)
    _texto(portada, 0.8, 4.5, 11.7, 0.6, f"Generado: {datetime.now():%d/%m/%Y %H:%M}", 16,
           color=(0x66, 0x66, 0x66), align=PP_ALIGN.CENTER)

    for s in slides:
        sl = prs.slides.add_slide(blank)
        _texto(sl, 0.4, 0.15, 9.0, 0.5, s["encabezado"], 16, True)
        _texto(sl, 9.0, 0.15, 3.9, 0.5, s["periodo"], 12, color=(0x66, 0x66, 0x66), align=PP_ALIGN.RIGHT)
        w_px, h_px = Image.open(io.BytesIO(s["png"])).size
        bx, by, bw, bh = 0.4, 0.75, ANCHO_SLIDE - 0.8, ALTO_SLIDE - 0.95
        esc = min(bw / w_px, bh / h_px)
        w, h = w_px * esc, h_px * esc
        sl.shapes.add_picture(io.BytesIO(s["png"]), Inches(bx + (bw - w) / 2), Inches(by + (bh - h) / 2),
                              width=Inches(w), height=Inches(h))
    return prs