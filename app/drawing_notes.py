"""Read labelled width annotations from the text layer of a drawing PDF.

This covers drawings that state a width beside its label, such as
"CARRIAGEWAY WIDTH 7500 mm" on a cross-section captioned "CH. 24+500". It reads text only.
It does not measure geometry, follow dimension lines or read scanned drawings.
"""

from contextlib import closing
from dataclasses import dataclass, field
from decimal import Decimal
import re
from threading import Lock

import pypdfium2 as pdfium
from pypdfium2 import raw as pdfium_raw

from app.package_models import EvidenceRef, Segment

PDFIUM = Lock()  # PDFium is not safe to call from two threads at once.
CHAINAGE = re.compile(r"(?<![\d+.])(\d{1,4})\+(\d{3})(?![\d+]|\.\d)")
WIDTH = re.compile(
    r"\b(?P<label>carriageway|shoulder)(?:\s+width)?\s*[:=]?\s*(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>mm|m)?(?![\w.])",
    re.IGNORECASE,
)
FIELDS = {"carriageway": "carriageway_m", "shoulder": "shoulder_m"}
METRES = {"m": Decimal(1), "mm": Decimal("0.001")}


@dataclass
class Note:
    """The widths a drawing states at one chainage."""

    station_m: int
    values: dict[str, set[Decimal]] = field(default_factory=dict)
    evidence: list[EvidenceRef] = field(default_factory=list)


def _metres(number: str, unit: str) -> Decimal:
    value = (Decimal(number) * METRES[unit.lower()]).normalize()
    # Keep one decimal place so 7000 mm reads as 7.0 m beside a schedule's 7.0.
    return value.quantize(Decimal("0.1")) if value == value.to_integral_value() else value


def chainage_text(metres: int) -> str:
    return f"km {metres // 1000}+{metres % 1000:03d}"


def _box(text_page, content: str, start: int, end: int, height: float) -> tuple | None:
    indices = [pdfium_raw.FPDFText_GetCharIndexFromTextIndex(text_page, index)
               for index in range(start, end) if not content[index].isspace()]
    if not indices or any(index < 0 for index in indices):
        return None
    boxes = [text_page.get_charbox(index) for index in indices]
    left, right = min(box[0] for box in boxes), max(box[2] for box in boxes)
    bottom, top = min(box[1] for box in boxes), max(box[3] for box in boxes)
    box = (max(0.0, left), max(0.0, height - top), right, height - bottom)
    return box if box[0] < box[2] and box[1] < box[3] else None


def read_notes(data: bytes, name: str) -> tuple[list[Note], list[str]]:
    notes: dict[int, Note] = {}
    issues: list[str] = []
    with PDFIUM, pdfium.PdfDocument(data) as document:
        for number in range(1, len(document) + 1):
            with closing(document[number - 1]) as page, closing(page.get_textpage()) as text_page:
                content = text_page.get_text_range()
                # Boxes are only trusted on unrotated pages. The page and text are still kept.
                height = page.get_height() if page.get_rotation() == 0 else None
                stations = {1000 * int(m[1]) + int(m[2]) for m in CHAINAGE.finditer(content)}
                for line in re.finditer(r"[^\r\n]+", content):
                    for match in WIDTH.finditer(line[0]):
                        quoted = " ".join(match[0].split())
                        if not match["unit"]:
                            issues.append(f"Page {number}: \"{quoted}\" has no unit and was not read.")
                            continue
                        here = {1000 * int(m[1]) + int(m[2]) for m in CHAINAGE.finditer(line[0])}
                        candidates = here if len(here) == 1 else stations
                        if len(candidates) != 1:
                            reason = "names no chainage" if not candidates else "names several chainages"
                            issues.append(f"Page {number}: \"{quoted}\" was not read because the page {reason}.")
                            continue
                        start = line.start() + match.start()
                        box = _box(text_page, content, start, start + len(match[0]), height) if height else None
                        station = next(iter(candidates))
                        note = notes.setdefault(station, Note(station))
                        value = _metres(match["number"], match["unit"])
                        note.values.setdefault(FIELDS[match["label"].lower()], set()).add(value)
                        note.evidence.append(EvidenceRef(document=name, page=number, box=box, text=quoted))
    return sorted(notes.values(), key=lambda note: note.station_m), issues


def drawing_rows(notes: list[Note], schedule: list[Segment]) -> tuple[list[Segment], list[str]]:
    """Attach each annotated chainage to the one schedule segment that contains it.

    The rows carry no chainage bounds, because a cross-section states a width at a
    station and says nothing about where the segment starts or ends.
    """
    issues: list[str] = []
    merged: dict[tuple[str, str], Note] = {}
    for note in notes:
        covering = [row for row in schedule if row.start_m is not None and row.end_m is not None
                    and row.start_m <= note.station_m <= row.end_m]
        where = chainage_text(note.station_m)
        if len(covering) != 1:
            issues.append(f"No schedule segment covers {where}." if not covering else
                          f"{where} lies in {len(covering)} schedule segments, so its widths were not assigned.")
            continue
        target = merged.setdefault(covering[0].key, Note(note.station_m))
        for name, values in note.values.items():
            target.values.setdefault(name, set()).update(values)
        target.evidence.extend(note.evidence)

    rows = []
    for (alignment, segment_id), note in merged.items():
        widths = {}
        for name, values in note.values.items():
            if len(values) == 1:
                widths[name] = next(iter(values))
            else:
                listed = ", ".join(f"{value} m" for value in sorted(values))
                issues.append(f"The drawing states {len(values)} different {name} values "
                              f"for segment {segment_id} ({listed}), so none was used.")
        if widths:
            rows.append(Segment(alignment=alignment, segment_id=segment_id, evidence=note.evidence[:20],
                                **widths))
    return rows, issues
