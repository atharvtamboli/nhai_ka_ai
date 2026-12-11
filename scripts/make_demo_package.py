"""Write a small synthetic DPR package with four planted defects for the upload demo.

    python scripts/make_demo_package.py [folder]

The folder defaults to artifacts/demo-package, which Git ignores. Upload the four PDFs on
the Package audit page. The audit should report exactly these failures:

    DPR-04  a 200 m gap between segments S2 and S3
    DPR-06  carriageway 7.0 m in the schedule against 7.5 m on the drawing for S1
    DPR-12  BOQ line E2 records 55.00 where 10 x 5.00 is 50.00
    DPR-13  the Earthwork subtotal states 350.00 where the lines add up to 355.00

Every value is invented. Nothing here comes from a real project or standard.
"""

from io import BytesIO
from pathlib import Path
import sys

from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
PAGE = (792, 500)
SCHEDULE = [
    ["Alignment", "Segment No", "Chainage From", "Chainage To", "Carriageway Width", "Shoulder Width"],
    ["Main", "S1", "24+000", "25+000", "7.0", "1.5"],
    ["Main", "S2", "25+000", "26+000", "7.0", "1.5"],
    ["Main", "S3", "26+200", "27+000", "7.0", "2.5"],
]
DRAWING = [
    ["TYPICAL CROSS SECTION AT CH. 24+500", "CARRIAGEWAY WIDTH 7500 mm", "PAVED SHOULDER 1500 mm"],
    ["TYPICAL CROSS SECTION AT CH. 25+400", "CARRIAGEWAY WIDTH 7000 mm", "SHOULDER WIDTH 1.5 m"],
    ["TYPICAL CROSS SECTION AT CH. 26+600", "CARRIAGEWAY WIDTH 7000 mm", "SHOULDER WIDTH 2.5 m"],
]
BOQ_LINES = [
    ["section", "item_code", "line_id", "unit", "quantity", "rate", "amount"],
    ["Earthwork", "E1", "1", "m3", "40", "7.50", "300.00"],
    ["Earthwork", "E2", "2", "m3", "10", "5.00", "55.00"],
]
BOQ_SUBTOTALS = [["section", "amount"], ["Earthwork", "350.00"]]


def table_pdf(title: str, rows: list[list[str]]) -> bytes:
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=PAGE, invariant=True)
    pdf.setTitle(title)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(36, 450, f"{title} (synthetic)")
    table = Table(rows, colWidths=[720 / len(rows[0])] * len(rows[0]), rowHeights=28)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black),
                               ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                               ("FONTSIZE", (0, 0), (-1, -1), 10)]))
    _, height = table.wrapOn(pdf, *PAGE)
    table.drawOn(pdf, 36, 420 - height)
    pdf.save()
    return output.getvalue()


def drawing_pdf(pages: list[list[str]]) -> bytes:
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=PAGE, invariant=True)
    pdf.setTitle("Cross-sections (synthetic)")
    for number, (caption, *notes) in enumerate(pages, start=1):
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(60, 450, caption)
        # A schematic carriageway with shoulders. The reader uses the labels, not the lines.
        pdf.setLineWidth(1.5)
        pdf.line(150, 250, 642, 250)
        pdf.line(150, 250, 110, 215)
        pdf.line(642, 250, 682, 215)
        pdf.setFont("Helvetica", 12)
        for index, note in enumerate(notes):
            pdf.drawString(290, 285 + 26 * index, note)
        pdf.setFont("Helvetica", 9)
        pdf.drawString(60, 40, f"Synthetic drawing GAD-0{number}. Not to scale.")
        pdf.showPage()
    pdf.save()
    return output.getvalue()


def demo_package() -> dict[str, bytes]:
    """The demo PDFs, keyed by the upload field each belongs in."""
    return {
        "schedule": table_pdf("Technical schedule", SCHEDULE),
        "drawing": drawing_pdf(DRAWING),
        "boq_lines": table_pdf("Bill of quantities", BOQ_LINES),
        "boq_subtotals": table_pdf("BOQ summary", BOQ_SUBTOTALS),
    }


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "artifacts" / "demo-package"
    folder.mkdir(parents=True, exist_ok=True)
    for kind, data in demo_package().items():
        (folder / f"{kind}.pdf").write_bytes(data)
        print(folder / f"{kind}.pdf")


if __name__ == "__main__":
    main()
