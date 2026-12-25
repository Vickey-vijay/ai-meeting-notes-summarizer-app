"""Export finished notes as a PDF or a Word document that match the notes page."""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

_FONT_CANDIDATES = [
    ("Body", r"C:\Windows\Fonts\arial.ttf"),
    ("Body", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
]
_BOLD_CANDIDATES = [r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def _fonts() -> tuple[str, str]:
    """Register a Unicode font when one is available; fall back to built-in Helvetica."""
    for (name, path), bold in zip(_FONT_CANDIDATES, _BOLD_CANDIDATES):
        if Path(path).exists():
            pdfmetrics.registerFont(TTFont("Body", path))
            pdfmetrics.registerFont(TTFont("BodyBold", bold if Path(bold).exists() else path))
            return "Body", "BodyBold"
    return "Helvetica", "Helvetica-Bold"


def _p(text: str) -> str:
    return escape(text).replace("\n", "<br/>")


def export_pdf(meeting: dict, out_path: Path) -> Path:
    notes = meeting["notes"]
    body_font, bold_font = _fonts()
    ss = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=ss["Title"], fontName=bold_font, fontSize=20, leading=24, alignment=0)
    h = ParagraphStyle("h", parent=ss["Heading2"], fontName=bold_font, fontSize=13, spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName=body_font, fontSize=10.5, leading=14)
    small = ParagraphStyle("s", parent=body, fontSize=9, textColor=colors.HexColor("#555555"))
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title=notes["title"], author="")
    flow = [Paragraph(_p(notes["title"]), title), Paragraph(_p(meeting["created_at"].replace("T", " ")), small)]
    flow += [Paragraph("Summary", h), Paragraph(_p(notes["summary"]), body)]
    flow.append(Paragraph("Key points", h))
    flow += [Paragraph("&bull; " + _p(k), body) for k in notes["key_points"]] or [Paragraph("None.", body)]
    flow.append(Paragraph("Decisions", h))
    flow += [Paragraph("&bull; " + _p(d), body) for d in notes["decisions"]] or [Paragraph("No decision was stated.", body)]
    flow.append(Paragraph("Action items", h))
    if notes["action_items"]:
        rows = [["Task", "Owner", "Deadline"]] + [[Paragraph(_p(a["task"]), body), Paragraph(_p(a["owner"]), body), Paragraph(_p(a["deadline"]), body)]
                                                  for a in notes["action_items"]]
        t = Table(rows, colWidths=[95 * mm, 38 * mm, 37 * mm], repeatRows=1)
        t.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, 0), bold_font), ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEAD8")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        flow.append(t)
    else:
        flow.append(Paragraph("No action item was stated.", body))
    flow.append(Spacer(1, 8))
    flow.append(Paragraph("Transcript", h))
    flow.append(Paragraph(_p(meeting.get("transcript") or ""), body))
    doc.build(flow)
    return Path(out_path)


def export_docx(meeting: dict, out_path: Path) -> Path:
    notes = meeting["notes"]
    d = Document()
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(11)
    d.add_heading(notes["title"], level=0)
    d.add_paragraph(meeting["created_at"].replace("T", " "))
    d.add_heading("Summary", level=1)
    d.add_paragraph(notes["summary"])
    d.add_heading("Key points", level=1)
    for k in notes["key_points"] or ["None."]:
        d.add_paragraph(k, style="List Bullet")
    d.add_heading("Decisions", level=1)
    for k in notes["decisions"] or ["No decision was stated."]:
        d.add_paragraph(k, style="List Bullet")
    d.add_heading("Action items", level=1)
    if notes["action_items"]:
        table = d.add_table(rows=1, cols=3)
        table.style = "Table Grid"
        for cell, text in zip(table.rows[0].cells, ("Task", "Owner", "Deadline")):
            cell.text = text
            cell.paragraphs[0].runs[0].bold = True
        for a in notes["action_items"]:
            row = table.add_row().cells
            row[0].text, row[1].text, row[2].text = a["task"], a["owner"], a["deadline"]
    else:
        d.add_paragraph("No action item was stated.")
    d.add_heading("Transcript", level=1)
    d.add_paragraph(meeting.get("transcript") or "")
    d.save(str(out_path))
    return Path(out_path)
