"""Generate the born-digital test PDFs from synthetic, redistributable data."""

from pathlib import Path

from reportlab.pdfgen import canvas

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SIZE = (540, 310)
NAVY = "#182B3C"
MUTED = "#476078"
TEAL = "#286652"
BORDER = "#A7B8C5"


def _document(path: Path, title: str, subtitle: str) -> canvas.Canvas:
    pdf = canvas.Canvas(str(path), pagesize=SIZE, invariant=True)
    pdf.setTitle(title)
    pdf.setAuthor("MargDrishti AI")
    pdf.setFillColor(TEAL)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(30, 278, "SYNTHETIC DPR FIXTURE")
    pdf.setFillColor(NAVY)
    pdf.setFont("Helvetica-Bold", 23)
    pdf.drawString(30, 244, title)
    pdf.setFillColor(MUTED)
    pdf.setFont("Helvetica", 11)
    pdf.drawString(30, 221, subtitle)
    return pdf


def write_schedule(path: Path, width: str = "7.0") -> None:
    pdf = _document(path, "Technical schedule", "S-01  /  Main carriageway  /  Rev A")
    pdf.setFillColor("#E8F0F4")
    pdf.rect(30, 158, 480, 32, fill=1, stroke=0)
    pdf.setFillColor(NAVY)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(44, 170, "Chainage")
    pdf.drawString(283, 170, "Carriageway width")
    pdf.setFont("Helvetica", 15)
    for y, station, value in [(133, "24+500", width), (94, "24+750", "7.0")]:
        pdf.drawString(44, y, f"KM {station}")
        pdf.drawString(283, y, f"{value} m")
        pdf.setStrokeColor(BORDER)
        pdf.line(30, y - 12, 510, y - 12)
    pdf.save()


def write_drawing(path: Path, widths: tuple[str, ...] = ("7.5",)) -> None:
    pdf = _document(path, "Typical cross-section", "GAD-04  /  Main carriageway  /  Rev A")
    pdf.setStrokeColor(NAVY)
    pdf.setFillColor("#E8F0F4")
    pdf.rect(112, 110, 316, 24, fill=1)
    pdf.setDash(5, 4)
    pdf.line(270, 103, 270, 141)
    pdf.setDash()
    pdf.setStrokeColor(TEAL)
    pdf.line(112, 151, 428, 151)
    for x in (112, 428):
        pdf.line(x, 143, x, 159)
    pdf.setFillColor(NAVY)
    pdf.setFont("Helvetica", 15)
    for index, width in enumerate(widths):
        pdf.drawString(112, 173 + index * 19, f"KM 24+500  Carriageway width: {width} m")
    pdf.setFillColor(MUTED)
    pdf.setFont("Helvetica", 10)
    pdf.drawString(30, 52, "Schematic only. Dimensions are provided by the text annotation.")
    pdf.save()


if __name__ == "__main__":
    FIXTURES.mkdir(parents=True, exist_ok=True)
    write_schedule(FIXTURES / "schedule.pdf")
    write_drawing(FIXTURES / "drawing.pdf")
