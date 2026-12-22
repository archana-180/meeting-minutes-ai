"""PDF (reportlab) and DOCX (python-docx) export of the meeting minutes. Fully local."""
import os
import platform
from pathlib import Path
from xml.sax.saxutils import escape

_FONT_CANDIDATES = {
    "latin": [
        ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
    ],
    # Telugu, Hindi, Tamil, etc.
    "indic": [
        ("C:/Windows/Fonts/Nirmala.ttf", "C:/Windows/Fonts/NirmalaB.ttf"),
        ("C:/Windows/Fonts/Nirmala.ttc", "C:/Windows/Fonts/Nirmala.ttc"),
        ("/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSansTelugu-Bold.ttf"),
    ],
}


def _register_fonts(text: str):
    """Pick a Unicode TrueType font installed on this machine; fall back to built-in Helvetica."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    kind = "indic" if any(0x0900 <= ord(c) <= 0x0DFF for c in text) else "latin"
    for regular, bold in _FONT_CANDIDATES[kind] + (_FONT_CANDIDATES["latin"] if kind == "indic" else []):
        if os.path.exists(regular):
            try:
                pdfmetrics.registerFont(TTFont("MMFont", regular, subfontIndex=0))
                pdfmetrics.registerFont(TTFont("MMFont-Bold", bold if os.path.exists(bold) else regular, subfontIndex=0))
                return "MMFont", "MMFont-Bold"
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold"


def _all_text(doc: dict) -> str:
    parts = [doc["title"], doc["description"], doc["summary"]]
    parts += [p["text"] for p in doc["discussion_points"]] + [d["text"] for d in doc["decisions"]]
    parts += [a["description"] + (a.get("assignee") or "") for a in doc["action_items"]]
    parts += [a["name"] for a in doc["attendees"]]
    return " ".join(str(p) for p in parts if p)


def export_pdf(doc: dict, path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    regular, bold = _register_fonts(_all_text(doc))
    body = ParagraphStyle("body", fontName=regular, fontSize=10, leading=14)
    h1 = ParagraphStyle("h1", fontName=bold, fontSize=20, leading=24, spaceAfter=4)
    h2 = ParagraphStyle("h2", fontName=bold, fontSize=13, leading=16, spaceBefore=14, spaceAfter=6,
                        textColor=colors.HexColor("#1f3a8a"))
    meta = ParagraphStyle("meta", parent=body, textColor=colors.HexColor("#555555"))
    p = lambda t, st=body: Paragraph(escape(str(t)).replace("\n", "<br/>"), st)

    story = [p(doc["title"], h1)]
    bits = [b for b in (doc.get("date"), f"Duration {doc['duration']}" if doc.get("duration") else None) if b]
    if bits:
        story.append(p("   |   ".join(bits), meta))
    if doc["description"]:
        story.append(p(doc["description"], meta))

    if doc["attendees"]:
        story.append(p("Participants", h2))
        rows = [[p(a["name"]), p(f"{a['share']}% of speaking time")] for a in doc["attendees"]]
        t = Table(rows, colWidths=[90 * mm, 70 * mm])
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(t)

    story += [p("Summary", h2), p(doc["summary"] or "No summary.")]

    story.append(p("Key discussion points", h2))
    for pt in doc["discussion_points"] or [{"text": "None recorded.", "time": ""}]:
        story += [p(f"[{pt['time']}]  {pt['text']}" if pt.get("time") else pt["text"]), Spacer(1, 4)]

    story.append(p("Decisions", h2))
    for d in doc["decisions"] or [{"text": "None recorded.", "time": ""}]:
        who = f" ({d['speaker']})" if d.get("speaker") else ""
        story += [p(f"- {d['text']}{who}"), Spacer(1, 3)]

    story.append(p("Action items", h2))
    if doc["action_items"]:
        rows = [[p("Task", ParagraphStyle("th", parent=body, fontName=bold)), p("Owner", ParagraphStyle("th2", parent=body, fontName=bold)),
                 p("Deadline", ParagraphStyle("th3", parent=body, fontName=bold)), p("Status", ParagraphStyle("th4", parent=body, fontName=bold))]]
        rows += [[p(a["description"]), p(a.get("assignee") or "-"), p(a.get("deadline") or "-"), p(a.get("status", "open"))]
                 for a in doc["action_items"]]
        t = Table(rows, colWidths=[85 * mm, 32 * mm, 28 * mm, 18 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8ecf8")),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(t)
    else:
        story.append(p("None recorded."))

    story += [Spacer(1, 16), p(f"Generated locally on {doc['generated_at']}", meta)]
    path.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                      bottomMargin=18 * mm, title=doc["title"]).build(story)


def export_docx(doc: dict, path: Path) -> None:
    from docx import Document
    from docx.shared import Pt

    d = Document()
    d.styles["Normal"].font.size = Pt(10.5)
    d.add_heading(doc["title"], level=0)
    bits = [b for b in (doc.get("date"), f"Duration {doc['duration']}" if doc.get("duration") else None) if b]
    if bits:
        d.add_paragraph("   |   ".join(bits))
    if doc["description"]:
        d.add_paragraph(doc["description"])

    if doc["attendees"]:
        d.add_heading("Participants", level=1)
        for a in doc["attendees"]:
            d.add_paragraph(f"{a['name']} - {a['share']}% of speaking time", style="List Bullet")

    d.add_heading("Summary", level=1)
    d.add_paragraph(doc["summary"] or "No summary.")

    d.add_heading("Key discussion points", level=1)
    for pt in doc["discussion_points"]:
        d.add_paragraph(f"[{pt['time']}] {pt['text']}", style="List Bullet")
    if not doc["discussion_points"]:
        d.add_paragraph("None recorded.")

    d.add_heading("Decisions", level=1)
    for dec in doc["decisions"]:
        who = f" ({dec['speaker']})" if dec.get("speaker") else ""
        d.add_paragraph(f"{dec['text']}{who}", style="List Bullet")
    if not doc["decisions"]:
        d.add_paragraph("None recorded.")

    d.add_heading("Action items", level=1)
    if doc["action_items"]:
        table = d.add_table(rows=1, cols=4)
        table.style = "Light Grid Accent 1"
        for cell, head in zip(table.rows[0].cells, ("Task", "Owner", "Deadline", "Status")):
            cell.text = head
        for a in doc["action_items"]:
            cells = table.add_row().cells
            cells[0].text = a["description"]
            cells[1].text = a.get("assignee") or "-"
            cells[2].text = a.get("deadline") or "-"
            cells[3].text = a.get("status", "open")
    else:
        d.add_paragraph("None recorded.")

    d.add_paragraph(f"\nGenerated locally on {doc['generated_at']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(path))
