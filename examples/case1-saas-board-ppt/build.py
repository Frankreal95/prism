"""Build before.pptx and after-prism.pptx for the VeloCloud Analytics Q3 2026 board review.

VeloCloud Analytics is a fictional company; every figure is illustrative.
Run:  python build.py   (requires python-pptx)
"""
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
LATIN, EA = "Helvetica Neue", "PingFang SC"

# keynote-signal palette (skill/brands/keynote-signal.yaml)
STAGE, DAYLIGHT, INK = "17181A", "FFFFFF", "171717"
MUTED, MUTED_ON_STAGE, HAIRLINE = "5C5F66", "A3A6AD", "D9DADC"
STAGE_RULE = "3A3C40"
RAMP = ["D9DADC", "C2C4C8", "A3A6AD", "6E7178"]
SIGNAL, POSITIVE = "FFE600", "15803D"

QUARTERS = ["Q3 2025", "Q4 2025", "Q1 2026", "Q2 2026", "Q3 2026"]
ARR = [13.0, 14.6, 15.9, 17.1, 18.4]  # $M at quarter end; Q3 2026 / Q3 2025 = +42%


def rgb(hex_):
    return RGBColor.from_string(hex_)


def set_fonts(rpr):
    """Explicit Latin + East Asian typefaces on one run/defRPr."""
    for tag in ("a:latin", "a:ea"):
        old = rpr.find(qn(tag))
        if old is not None:
            rpr.remove(old)
    latin, ea = OxmlElement("a:latin"), OxmlElement("a:ea")
    latin.set("typeface", LATIN)
    ea.set("typeface", EA)
    # Schema order inside rPr: ln, fill, effect, highlight, uLnTx/uLn, uFillTx/uFill, latin, ea, cs, sym ...
    anchor = None
    for tag in ("a:ln", "a:noFill", "a:solidFill", "a:gradFill", "a:effectLst", "a:highlight", "a:uLnTx", "a:uLn", "a:uFillTx", "a:uFill"):
        hit = rpr.find(qn(tag))
        if hit is not None:
            anchor = hit
    if anchor is None:
        rpr.insert(0, latin)
    else:
        anchor.addnext(latin)
    latin.addnext(ea)


def text(slide, x, y, w, h, runs, *, size=14, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, fill=None, spacing=None, line_spacing=None, tracking=None):
    """Add a textbox. `runs` is a str, or a list of paragraphs; each paragraph is a str or list of (text, overrides)."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    if fill:
        box.fill.solid()
        box.fill.fore_color.rgb = rgb(fill)
    paragraphs = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if spacing is not None and i:
            p.space_before = Pt(spacing)
        if line_spacing:
            p.line_spacing = line_spacing
        for chunk in ([(para, {})] if isinstance(para, str) else para):
            chunk_text, o = chunk if isinstance(chunk, tuple) else (chunk, {})
            r = p.add_run()
            r.text = chunk_text
            f = r.font
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.color.rgb = rgb(o.get("color", color))
            f.name = LATIN
            rpr = r._r.get_or_add_rPr()
            if o.get("tracking", tracking):
                rpr.set("spc", str(int(o.get("tracking", tracking) * 100)))
            set_fonts(rpr)
    return box


def rect(slide, x, y, w, h, fill, line=None, line_pt=0.75, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(line_pt)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    return s


def hairline(slide, x, y, w, color=HAIRLINE, pt=0.75):
    line = slide.shapes.add_connector(1, Inches(x), Inches(y), Inches(x + w), Inches(y))
    line.line.color.rgb = rgb(color)
    line.line.width = Pt(pt)
    return line


def background(slide, hex_):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(hex_)


def notes(slide, body):
    slide.notes_slide.notes_text_frame.text = body


def cell_border(cell, side, hex_=None, pt=0.75):
    """side in L/R/T/B. hex_=None writes an explicit no-line."""
    tcPr = cell._tc.get_or_add_tcPr()
    tag = qn(f"a:ln{side}")
    old = tcPr.find(tag)
    if old is not None:
        tcPr.remove(old)
    ln = OxmlElement(f"a:ln{side}")
    if hex_:
        ln.set("w", str(int(Pt(pt))))
        fill = OxmlElement("a:solidFill")
        clr = OxmlElement("a:srgbClr")
        clr.set("val", hex_)
        fill.append(clr)
        ln.append(fill)
    else:
        ln.append(OxmlElement("a:noFill"))
    # lnL, lnR, lnT, lnB must precede any cell fill element.
    order = ["L", "R", "T", "B"]
    successors = [tcPr.find(qn(f"a:ln{s}")) for s in order[order.index(side) + 1:]]
    successors += [tcPr.find(qn(t)) for t in ("a:noFill", "a:solidFill")]
    nxt = next((s for s in successors if s is not None), None)
    if nxt is None:
        tcPr.append(ln)
    else:
        nxt.addprevious(ln)


def write_cell(cell, value, *, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, tracking=None):
    cell.fill.background()
    cell.margin_left = cell.margin_right = Inches(0.08)
    cell.margin_top = cell.margin_bottom = Inches(0.06)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = value
    r.font.size, r.font.bold = Pt(size), bold
    r.font.color.rgb = rgb(color)
    r.font.name = LATIN
    rpr = r._r.get_or_add_rPr()
    if tracking:
        rpr.set("spc", str(int(tracking * 100)))
    set_fonts(rpr)


def chart_fonts(chart, size=12, color=MUTED):
    chart.font.size = Pt(size)
    chart.font.name = LATIN
    chart.font.color.rgb = rgb(color)
    for rpr in chart._chartSpace.xpath(".//a:defRPr"):
        set_fonts(rpr)


# --------------------------------------------------------------------------- after-prism.pptx
def build_after(path):
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    blank = deck.slide_layouts[6]

    # 1 · Thesis cover on charcoal stage
    s = deck.slides.add_slide(blank)
    background(s, STAGE)
    text(s, 0.75, 0.6, 7, 0.3, "VELOCLOUD ANALYTICS  ·  Q3 2026 BOARD REVIEW", size=12, color=MUTED_ON_STAGE, bold=True, tracking=1.5)
    text(s, 8.6, 0.6, 4.0, 0.3, "Board of Directors  ·  14 October 2026", size=12, color=MUTED_ON_STAGE, align=PP_ALIGN.RIGHT)
    text(s, 0.68, 1.35, 9.5, 2.3, "$18.4M", size=168, color=SIGNAL, bold=True, anchor=MSO_ANCHOR.BOTTOM)
    text(s, 0.78, 3.75, 9, 0.45, [[("Annual recurring revenue at quarter close  ·  ", {}), ("+42% YoY", {"bold": True})]],
         size=22, color=DAYLIGHT)
    text(s, 0.78, 4.55, 9.8, 1.2,
         "Growth is compounding efficiently. We ask the board to fund a $2.4M Enterprise tier in Q4.",
         size=30, color=DAYLIGHT, line_spacing=1.08)
    hairline(s, 0.78, 6.35, 11.8, STAGE_RULE)
    for i, (value, label) in enumerate([("118%", "net revenue retention"), ("79.2%", "gross margin"),
                                        ("14.2 mo", "CAC payback"), ("-$1.1M", "net burn, Q3 2026")]):
        text(s, 0.78 + i * 3.0, 6.55, 2.9, 0.4, [[(value + "  ", {"bold": True, "color": DAYLIGHT}), (label, {})]],
             size=14, color=MUTED_ON_STAGE)
    notes(s, "Replaces before.pptx slide 1 (bullet-wall executive summary). One thesis, one yellow focal number; "
             "the four supporting KPIs move to a quiet footer. VeloCloud Analytics is fictional; figures illustrative.")

    # 2 · Asymmetric focal metric + native chart
    s = deck.slides.add_slide(blank)
    background(s, DAYLIGHT)
    text(s, 0.75, 0.5, 6, 0.3, "01  ·  GROWTH", size=11, color=MUTED, bold=True, tracking=1.5)
    text(s, 0.75, 0.85, 11.8, 0.9, "ARR reached $18.4M, +42% YoY — existing customers carried the quarter",
         size=28, bold=True)
    text(s, 0.75, 2.0, 4.3, 1.2, "$18.4M", size=72, bold=True, anchor=MSO_ANCHOR.BOTTOM)
    text(s, 0.78, 3.2, 4.2, 0.35, [[("+42% YoY", {"bold": True, "color": POSITIVE}), ("   ARR, Q3 2026", {"color": MUTED})]], size=16)
    hairline(s, 0.78, 3.85, 3.9)
    text(s, 0.75, 4.05, 4.3, 0.95, "118%", size=54, bold=True, anchor=MSO_ANCHOR.BOTTOM)
    text(s, 0.78, 5.05, 3.9, 0.3, "Net revenue retention", size=14, color=MUTED)
    text(s, 0.78, 5.45, 3.9, 1.0,
         "Every $1.00 of ARR a year ago is worth $1.18 today, net of churn and contraction.",
         size=14, line_spacing=1.15)

    data = CategoryChartData(number_format='"$"0.0"M"')
    data.categories = QUARTERS
    data.add_series("ARR ($M, quarter end)", ARR)
    frame = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(5.5), Inches(2.0), Inches(7.1), Inches(4.5), data)
    chart = frame.chart
    chart.has_legend = False
    chart.has_title = False
    plot = chart.plots[0]
    plot.gap_width = 55
    plot.vary_by_categories = False
    plot.has_data_labels = True
    labels = plot.data_labels
    labels.number_format, labels.number_format_is_linked = '"$"0.0"M"', False
    labels.position = XL_LABEL_POSITION.OUTSIDE_END
    labels.font.size, labels.font.bold = Pt(14), True
    labels.font.color.rgb = rgb(INK)
    series = plot.series[0]
    for i, point_color in enumerate(RAMP + [SIGNAL]):
        point = series.points[i]
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = rgb(point_color)
        if point_color == SIGNAL:  # yellow on white needs an ink edge to clear 3:1 non-text contrast
            point.format.line.color.rgb = rgb(INK)
            point.format.line.width = Pt(1)
        else:
            point.format.line.fill.background()
    value_axis = chart.value_axis
    value_axis.visible = False
    value_axis.has_major_gridlines = False
    value_axis.minimum_scale, value_axis.maximum_scale = 0, 21
    cat = chart.category_axis
    cat.format.line.color.rgb = rgb(HAIRLINE)
    cat.tick_labels.font.size = Pt(13)
    chart_fonts(chart)
    text(s, 5.6, 6.65, 7.0, 0.3, "ARR = annualized contracted recurring revenue at quarter end. Q3 2026 highlighted.",
         size=10, color=MUTED, align=PP_ALIGN.RIGHT)
    notes(s, "Replaces before.pptx slides 2-3 (three boxed KPI cards and a bar chart that repeated the table). "
             "The chart is a native, editable clustered column chart; only the current quarter carries the signal colour.")

    # 3 · Hairline unit-economics matrix
    s = deck.slides.add_slide(blank)
    background(s, DAYLIGHT)
    text(s, 0.75, 0.5, 6, 0.3, "02  ·  UNIT ECONOMICS", size=11, color=MUTED, bold=True, tracking=1.5)
    text(s, 0.75, 0.85, 11.8, 0.9, "Go-to-market efficiency clears every board guardrail", size=28, bold=True)
    text(s, 0.75, 2.0, 3.8, 1.1, "14.2 mo", size=60, bold=True, anchor=MSO_ANCHOR.BOTTOM)
    text(s, 0.78, 3.15, 3.6, 0.3, "CAC payback, Q3 2026", size=14, color=MUTED)
    text(s, 0.78, 3.5, 3.6, 0.3, "1.6 months faster than Q2 2026", size=14, color=POSITIVE, bold=True)
    text(s, 0.78, 4.2, 3.5, 1.6,
         "Payback = sales & marketing spend ÷ (new ARR × gross margin). Faster payback is what makes the Enterprise ask fundable from current burn.",
         size=13, color=MUTED, line_spacing=1.15)

    rows = [
        ("METRIC", "Q3 2026", "Q2 2026", "GUARDRAIL", "STATUS"),
        ("Gross margin", "79.2%", "78.1%", "≥ 75%", "Within"),
        ("CAC payback", "14.2 mo", "15.8 mo", "≤ 18 mo", "Within"),
        ("Net revenue retention", "118%", "116%", "≥ 110%", "Within"),
        ("Net burn (quarter)", "-$1.1M", "-$1.6M", "≤ $1.8M", "Within"),
    ]
    tx, ty, widths = 4.95, 2.05, [2.65, 1.3, 1.3, 1.35, 1.05]
    tbl_shape = s.shapes.add_table(len(rows), len(widths), Inches(tx), Inches(ty), Inches(sum(widths)), Inches(0.5 + 0.78 * 4))
    tbl = tbl_shape.table
    tbl_shape._element.graphic.graphicData.tbl.tblPr.find(qn("a:tableStyleId")).text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
    tbl.first_row = False
    tbl.horz_banding = False
    for c, w in enumerate(widths):
        tbl.columns[c].width = Inches(w)
    tbl.rows[0].height = Inches(0.5)
    for r in range(1, len(rows)):
        tbl.rows[r].height = Inches(0.78)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = tbl.cell(r, c)
            align = PP_ALIGN.LEFT if c in (0, 4) else PP_ALIGN.RIGHT
            if r == 0:
                write_cell(cell, value, size=11, color=MUTED, bold=True, align=align, tracking=1)
            elif c == 4:
                write_cell(cell, value, size=15, color=POSITIVE, bold=True, align=align)
            else:
                write_cell(cell, value, size=18 if c == 1 else 16, color=INK if c != 2 else MUTED,
                           bold=c in (0, 1), align=align)
            for side in ("L", "R", "T"):
                cell_border(cell, side)
            cell_border(cell, "B", INK if r == 0 else HAIRLINE, 1.0 if r == 0 else 0.75)
    # single signal marker beside the row the narrative leans on (CAC payback)
    rect(s, tx - 0.16, ty + 0.5 + 0.78 + 0.14, 0.07, 0.5, SIGNAL)
    text(s, tx, 6.25, sum(widths), 0.3,
         "Guardrails approved by the board in January 2026. Q2 2026 shown for direction only.",
         size=10, color=MUTED)
    notes(s, "Replaces before.pptx slide 3 (bordered table plus redundant chart). No cell fills, 0.75pt hairlines, "
             "status in words and positive green rather than pastel badges.")

    # 4 · Decision ask + guardrails on stage
    s = deck.slides.add_slide(blank)
    background(s, STAGE)
    text(s, 0.75, 0.5, 6, 0.3, "03  ·  DECISION", size=11, color=MUTED_ON_STAGE, bold=True, tracking=1.5)
    text(s, 0.75, 0.85, 11.8, 0.9, "Approve $2.4M to launch the Enterprise tier in Q4 2026", size=30, bold=True, color=DAYLIGHT)
    plate = rect(s, 0.78, 2.15, 3.7, 2.45, SIGNAL)
    tf = plate.text_frame
    tf.margin_left = tf.margin_right = Inches(0.3)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, (t, sz, b) in enumerate([("$2.4M", 72, True), ("Q4 Enterprise tier ask", 16, True), ("two tranches, gated", 14, False)]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run()
        r.text = t
        r.font.size, r.font.bold = Pt(sz), b
        r.font.color.rgb = rgb(INK)
        r.font.name = LATIN
        set_fonts(r._r.get_or_add_rPr())

    def column(x, w, heading, items):
        text(s, x, 2.15, w, 0.3, heading, size=11, color=MUTED_ON_STAGE, bold=True, tracking=1.5)
        y = 2.6
        for lead, body in items:
            hairline(s, x, y, w, STAGE_RULE)
            text(s, x, y + 0.14, w, 0.8, [[(lead, {"bold": True, "color": DAYLIGHT, "size": 18})], body],
                 size=13, color=MUTED_ON_STAGE, spacing=2)
            y += 0.95
        hairline(s, x, y, w, STAGE_RULE)

    column(5.0, 3.55, "USE OF FUNDS", [
        ("$1.2M", "Enterprise sales pod: 4 AEs, 2 SEs"),
        ("$0.7M", "SOC 2 Type II, SSO/SCIM, audit logs"),
        ("$0.5M", "Implementation and customer success"),
    ])
    column(9.05, 3.55, "WE PAUSE TRANCHE 2 IF", [
        ("Pipeline < $6.0M", "qualified Enterprise pipeline by 30 Nov 2026"),
        ("Burn > $1.8M", "net burn in any quarter"),
        ("Margin < 75%", "blended gross margin"),
    ])
    hairline(s, 0.78, 6.35, 11.8, STAGE_RULE)
    text(s, 0.78, 6.55, 11.8, 0.4,
         [[("Vote requested today.  ", {"bold": True, "color": DAYLIGHT}),
           ("Tranche 1 ($1.4M) on approval; tranche 2 ($1.0M) at the 1 January 2027 gate review.", {})]],
         size=14, color=MUTED_ON_STAGE)
    notes(s, "Replaces before.pptx slide 4 (Next Steps bullets). The ask, its use of funds and its stop conditions "
             "sit on one slide so the board can vote without flipping back.")

    deck.save(path)


# --------------------------------------------------------------------------- before.pptx
def build_before(path):
    """A typical unassisted deck: default theme, bullet walls, boxed cards, pastel badges, redundant chart."""
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    content = deck.slide_layouts[1]

    def bullets(slide, items, size=20):
        body = slide.placeholders[1]
        body.left, body.top, body.width, body.height = Inches(0.6), Inches(1.5), Inches(12.1), Inches(5.6)
        tf = body.text_frame
        for i, item in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = item
            p.font.size = Pt(size)

    def title(slide, t):
        slide.shapes.title.text = t
        slide.shapes.title.left, slide.shapes.title.top = Inches(0.6), Inches(0.3)
        slide.shapes.title.width, slide.shapes.title.height = Inches(12.1), Inches(1.1)

    s = deck.slides.add_slide(content)
    title(s, "VeloCloud Analytics Q3 2026 Board Review - Executive Summary")
    bullets(s, [
        "Q3 2026 was a strong quarter for VeloCloud Analytics",
        "ARR reached $18.4M which is +42% YoY growth",
        "NRR was 118% showing strong expansion from existing customers",
        "Gross Margin improved to 79.2%",
        "CAC Payback is now 14.2 mo (improved from last quarter)",
        "Net Burn for the quarter was -$1.1M",
        "We continued to invest in product, sales and marketing",
        "We are requesting $2.4M for the Q4 Enterprise Tier launch",
        "See following slides for more details",
    ])

    s = deck.slides.add_slide(content)
    title(s, "Key Performance Indicators")
    s.placeholders[1]._element.getparent().remove(s.placeholders[1]._element)
    cards = [("ARR", "$18.4M", "+42% YoY", "On Track"), ("NRR", "118%", "vs 116% Q2", "Healthy"),
             ("Gross Margin", "79.2%", "vs 78.1% Q2", "Good")]
    for i, (name, value, sub, badge) in enumerate(cards):
        x = 0.8 + i * 4.0
        card = rect(s, x, 1.9, 3.6, 4.2, "F2F2F2", line="BFBFBF", line_pt=1.5, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        card.shadow.inherit = True
        text(s, x + 0.3, 2.2, 3.0, 0.5, name, size=20, color="595959", bold=True, align=PP_ALIGN.CENTER, fill="F2F2F2")
        text(s, x + 0.3, 2.9, 3.0, 1.0, value, size=44, color="1F4E79", bold=True, align=PP_ALIGN.CENTER, fill="F2F2F2")
        text(s, x + 0.3, 4.0, 3.0, 0.5, sub, size=16, color="A6A6A6", align=PP_ALIGN.CENTER, fill="F2F2F2")
        text(s, x + 0.9, 4.9, 1.8, 0.45, badge, size=14, color="9ED8B0", bold=True, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE, fill="E7F6EC")
    text(s, 0.8, 6.4, 11, 0.4, "CAC Payback: 14.2 mo   |   Net Burn: -$1.1M", size=14, color="A6A6A6")

    s = deck.slides.add_slide(content)
    title(s, "Financial Performance")
    s.placeholders[1]._element.getparent().remove(s.placeholders[1]._element)
    rows = [("Quarter", "ARR ($M)"), *[(q, f"{v:.1f}") for q, v in zip(QUARTERS, ARR)]]
    tbl = s.shapes.add_table(len(rows), 2, Inches(0.6), Inches(1.7), Inches(4.8), Inches(3.6)).table
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            tbl.cell(r, c).text = v
            for side in "LRTB":
                cell_border(tbl.cell(r, c), side, "000000", 1.5)
    data = CategoryChartData()
    data.categories = QUARTERS
    data.add_series("ARR ($M)", ARR)
    frame = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(5.9), Inches(1.6), Inches(6.9), Inches(4.4), data)
    frame.chart.has_title = True
    frame.chart.chart_title.text_frame.text = "ARR by Quarter"
    frame.chart.plots[0].has_data_labels = True
    border = rect(s, 5.8, 1.5, 7.1, 4.6, None, line="000000", line_pt=2)
    text(s, 0.6, 6.3, 12, 0.6, "Gross Margin 79.2% | CAC Payback 14.2 mo | Net Burn -$1.1M | NRR 118%",
         size=14, color="BFBFBF")

    s = deck.slides.add_slide(content)
    title(s, "Next Steps & Ask")
    bullets(s, [
        "Launch Enterprise Tier in Q4 2026",
        "Hire more sales people",
        "Improve security and compliance (SOC 2, SSO)",
        "Continue to improve CAC Payback",
        "Keep burn under control",
        "Ask: $2.4M investment for Q4 Enterprise Tier",
        "Questions?",
    ])
    deck.save(path)


if __name__ == "__main__":
    build_before(HERE / "before.pptx")
    build_after(HERE / "after-prism.pptx")
    print("built", HERE / "before.pptx", HERE / "after-prism.pptx")
