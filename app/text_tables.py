"""Read simple tables from the text layer of a PDF when Docling is not installed.

This covers born-digital tables whose header sits on one line and whose columns are
separated by clear gaps. It does not read scans, wrapped headers or tables that
continue on a later page without repeating the header. Rows from this reader are
always left for a reviewer to accept.
"""

from contextlib import closing
from dataclasses import dataclass

import pypdfium2 as pdfium
from pypdfium2 import raw as pdfium_raw

from app.drawing_notes import PDFIUM
from app.ingestion import RECORD_TYPES, Block, Kind, _header
from app.package_models import EvidenceRef

ADAPTER = "text layer"
MAX_PAGES = 400


@dataclass
class Cell:
    text: str
    left: float
    right: float


@dataclass
class Line:
    cells: list[Cell]
    bottom: float
    top: float


def _lines(text_page) -> list[Line]:
    """Group the page's characters into lines, and each line into cells split at wide gaps."""
    glyphs = []
    for index in range(text_page.count_chars()):
        char = chr(pdfium_raw.FPDFText_GetUnicode(text_page, index))
        left, bottom, right, top = text_page.get_charbox(index, loose=True)
        if not char.isspace() and char.isprintable() and right > left and top > bottom:
            glyphs.append((char, left, bottom, right, top))
    rows: list[list[tuple]] = []
    for glyph in sorted(glyphs, key=lambda item: -item[2]):
        height = glyph[4] - glyph[2]
        if rows and abs(rows[-1][0][2] - glyph[2]) <= .3 * height:
            rows[-1].append(glyph)
        else:
            rows.append([glyph])
    lines = []
    for row in rows:
        row.sort(key=lambda item: item[1])
        cells = [Cell(row[0][0], row[0][1], row[0][3])]
        for char, left, bottom, right, top in row[1:]:
            cell, gap, height = cells[-1], left - cells[-1].right, top - bottom
            if gap > .9 * height:
                cells.append(Cell(char, left, right))
            else:
                cell.text += (" " if gap > .15 * height else "") + char
                cell.right = max(cell.right, right)
        lines.append(Line(cells, min(item[2] for item in row), max(item[4] for item in row)))
    return lines


def _place(cells: list[Cell], header: list[Cell]) -> list[str]:
    """Put each cell under the header it overlaps most, so a blank cell stays blank."""
    if len(cells) == len(header):
        return [cell.text for cell in cells]
    row = [""] * len(header)
    for cell in cells:
        def distance(column: int) -> tuple[float, float]:
            head = header[column]
            overlap = min(cell.right, head.right) - max(cell.left, head.left)
            return (-overlap, abs((cell.left + cell.right) - (head.left + head.right)))
        column = min(range(len(header)), key=distance)
        row[column] = f"{row[column]} {cell.text}".strip()
    return row


def text_layer_blocks(data: bytes, name: str, kind: Kind) -> list[Block]:
    model = RECORD_TYPES[kind]
    required = {field for field, info in model.model_fields.items()
                if field != "evidence" and info.is_required()}
    blocks = []
    with PDFIUM, pdfium.PdfDocument(data) as document:
        for number in range(1, min(len(document), MAX_PAGES) + 1):
            with closing(document[number - 1]) as page, closing(page.get_textpage()) as text_page:
                # Boxes are only trusted on unrotated pages.
                height = page.get_height() if page.get_rotation() == 0 else None
                lines = _lines(text_page)

            def reference(line: Line, text: str) -> EvidenceRef:
                box = None
                if height:
                    box = (max(0.0, line.cells[0].left), max(0.0, height - line.top),
                           line.cells[-1].right, height - line.bottom)
                    box = box if box[0] < box[2] and box[1] < box[3] else None
                return EvidenceRef(document=name, page=number, box=box, text=text[:8000])

            def is_header(line: Line) -> bool:
                return len(line.cells) > 1 and required <= {_header(cell.text) for cell in line.cells}

            index = 0
            while index < len(lines):
                head = lines[index]
                index += 1
                if not is_header(head):
                    continue
                rows, evidence, previous, pitch = [[cell.text for cell in head.cells]], [head], head, None
                while index < len(lines) and not is_header(lines[index]):
                    line = lines[index]
                    step = previous.bottom - line.bottom
                    # A gap much wider than the first row's marks the end of the table.
                    if pitch is not None and step > 2.5 * pitch:
                        break
                    pitch = pitch or step
                    rows.append(_place(line.cells, head.cells))
                    evidence.append(line)
                    previous = line
                    index += 1
                texts = [" | ".join(row) for row in rows]
                refs = [[reference(line, text)] for line, text in zip(evidence, texts)]
                blocks.append(Block("\n".join(texts), [refs[0][0]], rows, refs))
    return blocks
