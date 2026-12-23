"""Analiz raporunu Word (.docx) veya Excel (.xlsx) dosyasına çevirir. Sunucuda hiçbir şey saklanmaz."""
import io
from datetime import datetime

import audit
from analysis_engine import Report, Table
from analysis_text import SUP, Words


def download(kind: str, report: Report, w: Words) -> tuple:
    """(içerik, dosya türü). kind: docx veya xlsx"""
    if kind == "docx":
        return to_docx(report, w), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return to_xlsx(report, w), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _stamp(w: Words) -> str:
    return w("report_generated", d=datetime.now(audit.TR_TZ).strftime("%d.%m.%Y" if w.lang == "tr" else "%Y-%m-%d"))


def _flow_line(report: Report) -> str:
    return "; ".join(f"{name}: {n}" for name, n in report.flow["rows"]) if report.flow else ""


def to_docx(report: Report, w: Words) -> bytes:
    from docx import Document                      # yalnızca indirme anında yüklenir (bellek)
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    if max(len(t.head) for t in report.tables) > 6:
        page.orientation, page.page_width, page.page_height = WD_ORIENT.LANDSCAPE, Cm(29.7), Cm(21)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Cm(2)
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(11)
    style.paragraph_format.space_after = Pt(4)

    def line(row, edge, size):
        """Yayın tablosu: yalnızca başlığın üstünde ve altında, tablonun sonunda yatay çizgi."""
        for cell in row.cells:
            props = cell._tc.get_or_add_tcPr()
            borders = props.find(qn("w:tcBorders"))
            if borders is None:
                borders = OxmlElement("w:tcBorders")
                props.append(borders)
            el = OxmlElement(f"w:{edge}")
            for key, value in (("val", "single"), ("sz", str(size)), ("space", "0"), ("color", "000000")):
                el.set(qn(f"w:{key}"), value)
            borders.append(el)

    def write(cell, text, bold=False, indent=False, right=False):
        par = cell.paragraphs[0]
        par.paragraph_format.space_after = Pt(1)
        par.paragraph_format.left_indent = Cm(0.5) if indent else None
        if right:
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        body, _, mark = text.partition(SUP)
        for part, raised in ((body, False), (mark, True)):
            if part:
                run = par.add_run(part)
                run.bold, run.font.size, run.font.superscript = bold, Pt(10), raised or None

    def add(t: Table):
        par = doc.add_paragraph()
        par.paragraph_format.space_before, par.paragraph_format.keep_with_next = Pt(12), True
        par.add_run(t.title).bold = True
        grid = doc.add_table(rows=1, cols=len(t.head))
        for i, (cell, text) in enumerate(zip(grid.rows[0].cells, t.head)):
            write(cell, text, bold=True, right=i > 0)
        repeat = OxmlElement("w:tblHeader")
        repeat.set(qn("w:val"), "true")
        grid.rows[0]._tr.get_or_add_trPr().append(repeat)
        for cells, indent in zip(t.rows, t.indent):
            row = grid.add_row()
            for i, (cell, text) in enumerate(zip(row.cells, cells)):
                write(cell, text, indent=bool(indent) and i == 0, right=i > 0)
        # Sütun genişliği içeriğe göre: ilk sütun (değişken adı) en geniş
        longest = [max(len(x.replace(SUP, "")) for x in [h, *(row[i] for row in t.rows)]) for i, h in enumerate(t.head)]
        weights = [min(max(k + 3, 9), 36 if i == 0 else 20) for i, k in enumerate(longest)]
        room = page.page_width - page.left_margin - page.right_margin
        grid.autofit = False
        for i, weight in enumerate(weights):
            width = int(room * weight / sum(weights))
            grid.columns[i].width = width
            for row in grid.rows:
                row.cells[i].width = width
        line(grid.rows[0], "top", 8)
        line(grid.rows[0], "bottom", 6)
        line(grid.rows[-1], "bottom", 8)
        for note in t.notes:
            par = doc.add_paragraph()
            par.paragraph_format.space_after = Pt(0)
            par.add_run(note).font.size = Pt(10)

    title = doc.add_paragraph()
    run = title.add_run(report.title)
    run.bold, run.font.size = True, Pt(14)
    if report.source:
        doc.add_paragraph(report.source)
    doc.add_paragraph(_flow_line(report))
    for t in report.tables:
        add(t)
    for text in report.warnings:
        doc.add_paragraph(text)
    doc.add_paragraph(_stamp(w)).paragraph_format.space_before = Pt(12)
    doc.core_properties.author, doc.core_properties.title = "BKLabs", report.title
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def to_xlsx(report: Report, w: Words) -> bytes:
    from openpyxl import Workbook
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.styles import Alignment, Border, Font, Side
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "Analiz" if w.lang == "tr" else "Analysis"
    line, bold = Side(style="thin"), Font(bold=True)
    widths = {}

    def put(row, col, text, font=None, indent=0, border=None, measure=True):
        cell = sheet.cell(row=row, column=col)
        body, _, mark = str(text).partition(SUP)
        if mark:
            cell.value = CellRichText(*([body] if body else []), TextBlock(InlineFont(vertAlign="superscript"), mark))
        else:
            cell.value = body
            cell.data_type = "s"        # "=" ile başlayan ad formül sayılmasın
        if font:
            cell.font = font
        cell.alignment = Alignment(indent=indent, horizontal="left" if col == 1 or not measure else "center", vertical="top")
        if border:
            cell.border = border
        if measure:
            widths[col] = max(widths.get(col, 10), min(60, len(str(text)) + 2))

    put(1, 1, report.title, Font(bold=True, size=13), measure=False)
    put(2, 1, _flow_line(report), measure=False)
    put(3, 1, report.source, measure=False)
    r = 5
    for t in report.tables:
        put(r, 1, t.title, bold, measure=False)
        r += 1
        for c, text in enumerate(t.head, start=1):
            put(r, c, text, bold, border=Border(top=line, bottom=line))
        for i, (cells, indent) in enumerate(zip(t.rows, t.indent)):
            r += 1
            for c, text in enumerate(cells, start=1):
                put(r, c, text, indent=indent if c == 1 else 0, border=Border(bottom=line) if i == len(t.rows) - 1 else None)
        for note in t.notes:
            r += 1
            put(r, 1, note, measure=False)
        r += 2
    for text in report.warnings + [_stamp(w)]:
        put(r, 1, text, measure=False)
        r += 1
    for col, width in widths.items():
        sheet.column_dimensions[get_column_letter(col)].width = width
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
