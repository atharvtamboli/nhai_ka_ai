from decimal import Decimal
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops
import pypdfium2 as pdfium
import pytest

from app.audit import audit_package
from scripts.make_fixtures import write_drawing

FIXTURES = Path(__file__).parent / "fixtures"


def test_mismatch_uses_pdf_measurements_and_highlights():
    files = {source: (FIXTURES / f"{source}.pdf").read_bytes() for source in ("schedule", "drawing")}
    audit, previews = audit_package(files)

    assert audit.chainage == "24+500"
    assert audit.status == "fail"
    assert audit.difference_m == Decimal("0.5")
    for source, width in (("schedule", "7.0"), ("drawing", "7.5")):
        reading = audit.evidence[source]
        assert reading.width_m == Decimal(width)
        assert reading.raw_value == f"{width} m"
        assert reading.page == 1

        with pdfium.PdfDocument(files[source]) as document:
            page = document[0]
            assert page.get_textpage().get_text_bounded(*reading.box) == reading.raw_value
            bitmap = page.render(scale=2)
            original = bitmap.to_pil().convert("RGB")
            coordinates = bitmap.get_posconv(page)
            left, bottom, right, top = reading.box
            x0, y0 = coordinates.to_bitmap(left, top)
            x1, y1 = coordinates.to_bitmap(right, bottom)
            preview = Image.open(BytesIO(previews[source])).convert("RGB")
            changed = ImageChops.difference(preview, original).getbbox()
            assert changed == (x0 - 6, y0 - 6, x1 + 7, y1 + 7)


@pytest.mark.parametrize(
    ("widths", "status", "difference"),
    [(("7.00",), "pass", Decimal("0")), ((), "inconclusive", None),
     (("7.5", "8.0"), "inconclusive", None)],
)
def test_rule_handles_matching_missing_and_ambiguous_measurements(tmp_path, widths, status, difference):
    drawing = tmp_path / "drawing.pdf"
    write_drawing(drawing, widths)
    audit, previews = audit_package(
        {"schedule": (FIXTURES / "schedule.pdf").read_bytes(), "drawing": drawing.read_bytes()}
    )
    assert audit.status == status
    assert audit.difference_m == difference
    assert ("drawing" in previews) is (status == "pass")
