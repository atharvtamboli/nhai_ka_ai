"""Small PDFs built in memory for the upload, table and drawing tests."""

from io import BytesIO

from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

SCHEDULE_COLUMNS = ["alignment", "segment_id", "start_m", "end_m", "carriageway_m", "shoulder_m"]
SCHEDULE_ROWS = [["Main", "S1", "24+000", "25+000", "7.0", "1.5"],
                 ["Main", "S2", "25+000", "26+000", "7.0", "1.5"]]


def table_pdf(rows, *, title="Technical schedule", rotation=0, after=()):
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=(792, 500), invariant=True)
    pdf.setPageRotation(rotation)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(36, 450, title)
    table = Table(rows, colWidths=[720 / len(rows[0])] * len(rows[0]), rowHeights=28)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 10)]))
    _, height = table.wrapOn(pdf, 792, 500)
    table.drawOn(pdf, 36, 420 - height)
    pdf.setFont("Helvetica", 10)
    for index, line in enumerate(after):
        pdf.drawString(36, 420 - height - 90 - 16 * index, line)
    pdf.save()
    return output.getvalue()


def drawing_pdf(*pages, rotation=0):
    """Each page is a list of text lines, drawn top to bottom."""
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=(792, 500), invariant=True)
    for lines in pages:
        pdf.setPageRotation(rotation)
        pdf.setFont("Helvetica", 12)
        for index, line in enumerate(lines):
            pdf.drawString(60, 440 - 40 * index, line)
        pdf.showPage()
    pdf.save()
    return output.getvalue()
