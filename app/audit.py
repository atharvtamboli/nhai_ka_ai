"""Extract and compare the measurements in the synthetic DPR package."""

from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import re
from typing import Literal

from PIL import Image, ImageDraw
from pydantic import BaseModel
import pypdfium2 as pdfium
from pypdfium2 import raw as pdfium_raw

CHAINAGE = "24+500"
RULE_VERSION = "carriageway-width@1"
Source = Literal["schedule", "drawing"]
PATTERNS = {
    "schedule": re.compile(
        rf"^KM {re.escape(CHAINAGE)}[ \t]+(?P<value>(?P<width>\d+(?:\.\d+)?) m)\r?$",
        re.MULTILINE,
    ),
    "drawing": re.compile(
        rf"^KM {re.escape(CHAINAGE)}[ \t]+Carriageway width: "
        r"(?P<value>(?P<width>\d+(?:\.\d+)?) m)\r?$",
        re.MULTILINE,
    ),
}


class Evidence(BaseModel):
    source: Source
    page: int
    raw_value: str
    width_m: Decimal
    # PDF canvas coordinates in points, in left, bottom, right, top order.
    box: tuple[float, float, float, float]


class Audit(BaseModel):
    id: str
    chainage: str = CHAINAGE
    rule_version: str = RULE_VERSION
    status: Literal["pass", "fail", "inconclusive"]
    difference_m: Decimal | None = None
    evidence: dict[Source, Evidence]


def _find_evidence(
    text: pdfium.PdfTextPage, source: Source, page: int
) -> list[Evidence]:
    content = text.get_text_range()
    readings = []
    for match in PATTERNS[source].finditer(content):
        start, end = match.span("value")
        # PDFium counts text and PDF character positions separately.
        indices = [
            pdfium_raw.FPDFText_GetCharIndexFromTextIndex(text, index)
            for index in range(start, end)
            if not content[index].isspace()
        ]
        if any(index < 0 for index in indices):
            continue
        boxes = [text.get_charbox(index) for index in indices]
        readings.append(
            Evidence(
                source=source,
                page=page,
                raw_value=match["value"],
                width_m=Decimal(match["width"]),
                box=(
                    min(box[0] for box in boxes),
                    min(box[1] for box in boxes),
                    max(box[2] for box in boxes),
                    max(box[3] for box in boxes),
                ),
            )
        )
    return readings


def _render_highlight(page: pdfium.PdfPage, evidence: Evidence) -> bytes:
    return render_box(page, evidence.box)


def render_box(page: pdfium.PdfPage, box: tuple[float, float, float, float], *, scale: float = 2) -> bytes:
    bitmap = page.render(scale=scale)
    try:
        image = bitmap.to_pil().convert("RGBA")
        coordinates = bitmap.get_posconv(page)
        left, bottom, right, top = box
        corners = [
            coordinates.to_bitmap(x, y)
            for x, y in [(left, bottom), (left, top), (right, bottom), (right, top)]
        ]
        xs, ys = zip(*corners)
        overlay = Image.new("RGBA", image.size)
        ImageDraw.Draw(overlay).rectangle(
            (min(xs) - 6, min(ys) - 6, max(xs) + 6, max(ys) + 6),
            fill=(255, 210, 50, 105),
            outline=(156, 94, 0, 255),
            width=2,
        )
        result = BytesIO()
        Image.alpha_composite(image, overlay).convert("RGB").save(result, format="PNG")
        return result.getvalue()
    finally:
        bitmap.close()


def _read_source(data: bytes, source: Source) -> tuple[Evidence | None, bytes | None]:
    readings = []
    with pdfium.PdfDocument(data) as document:
        for number in range(len(document)):
            page = document[number]
            try:
                text = page.get_textpage()
                try:
                    readings.extend(_find_evidence(text, source, number + 1))
                finally:
                    text.close()
            finally:
                page.close()
        if len(readings) != 1:
            return None, None
        evidence = readings[0]
        page = document[evidence.page - 1]
        try:
            return evidence, _render_highlight(page, evidence)
        finally:
            page.close()


def audit_package(files: dict[Source, bytes]) -> tuple[Audit, dict[Source, bytes]]:
    # The web app runs this once at startup. PDFium calls stay on that thread.
    evidence: dict[Source, Evidence] = {}
    previews: dict[Source, bytes] = {}
    audit_key = sha256(f"{RULE_VERSION}:{CHAINAGE}".encode())
    for source in ("schedule", "drawing"):
        data = files[source]
        audit_key.update(sha256(data).digest())
        reading, preview = _read_source(data, source)
        if reading is not None and preview is not None:
            evidence[source] = reading
            previews[source] = preview

    audit_id = audit_key.hexdigest()
    if len(evidence) != 2:
        return Audit(id=audit_id, status="inconclusive", evidence=evidence), previews

    difference = abs(evidence["schedule"].width_m - evidence["drawing"].width_m)
    return Audit(
        id=audit_id,
        status="fail" if difference else "pass",
        difference_m=difference,
        evidence=evidence,
    ), previews
