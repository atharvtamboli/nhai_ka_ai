from decimal import Decimal

import pypdfium2 as pdfium

from app.drawing_notes import drawing_rows, read_notes
from app.package_models import Segment
from pdfs import drawing_pdf

SCHEDULE = [Segment(alignment="Main", segment_id="S1", start_m=24000, end_m=25000, carriageway_m="7.0"),
            Segment(alignment="Main", segment_id="S2", start_m=25000, end_m=26000, carriageway_m="7.0")]


def test_reads_labelled_widths_at_the_page_chainage():
    data = drawing_pdf(["TYPICAL CROSS SECTION AT CH. 24+500", "CARRIAGEWAY WIDTH 7500 mm", "PAVED SHOULDER 1.5 m"])
    notes, issues = read_notes(data, "gad.pdf")
    assert issues == []
    assert [(note.station_m, note.values) for note in notes] == [
        (24500, {"carriageway_m": {Decimal("7.5")}, "shoulder_m": {Decimal("1.5")}})]
    ref = notes[0].evidence[0]
    assert (ref.document, ref.page, ref.text) == ("gad.pdf", 1, "CARRIAGEWAY WIDTH 7500 mm")
    with pdfium.PdfDocument(data) as document:
        page = document[0]
        left, top, right, bottom = ref.box
        found = page.get_textpage().get_text_bounded(left, page.get_height() - bottom, right, page.get_height() - top)
    assert found == "CARRIAGEWAY WIDTH 7500 mm"


def test_a_chainage_on_the_same_line_wins_over_the_page():
    data = drawing_pdf(["KM 24+500 CARRIAGEWAY 7.0 m", "KM 25+400 CARRIAGEWAY 7.5 m"])
    notes, issues = read_notes(data, "gad.pdf")
    assert issues == []
    assert {note.station_m: note.values["carriageway_m"] for note in notes} == {
        24500: {Decimal("7.0")}, 25400: {Decimal("7.5")}}


def test_unreadable_annotations_are_reported_not_guessed():
    data = drawing_pdf(["CH. 24+500", "CARRIAGEWAY WIDTH 7500"],
                       ["CH. 24+500 AND CH. 25+400", "CARRIAGEWAY WIDTH 7.0 m"],
                       ["CARRIAGEWAY WIDTH 7.0 m"])
    notes, issues = read_notes(data, "gad.pdf")
    assert notes == []
    assert issues == [
        'Page 1: "CARRIAGEWAY WIDTH 7500" has no unit and was not read.',
        'Page 2: "CARRIAGEWAY WIDTH 7.0 m" was not read because the page names several chainages.',
        'Page 3: "CARRIAGEWAY WIDTH 7.0 m" was not read because the page names no chainage.',
    ]


def test_notes_join_the_schedule_segment_that_contains_them():
    data = drawing_pdf(["CH. 24+500", "CARRIAGEWAY WIDTH 7500 mm"], ["CH. 25+400", "CARRIAGEWAY WIDTH 7000 mm"],
                       ["CH. 31+000", "CARRIAGEWAY WIDTH 7000 mm"])
    notes, _ = read_notes(data, "gad.pdf")
    rows, issues = drawing_rows(notes, SCHEDULE)
    assert [(row.segment_id, str(row.carriageway_m), row.start_m, row.end_m) for row in rows] == [
        ("S1", "7.5", None, None), ("S2", "7.0", None, None)]
    assert issues == ["No schedule segment covers km 31+000."]


def test_a_shared_boundary_or_conflicting_values_assign_nothing():
    boundary, _ = read_notes(drawing_pdf(["CH. 25+000", "CARRIAGEWAY WIDTH 7.0 m"]), "gad.pdf")
    assert drawing_rows(boundary, SCHEDULE) == (
        [], ["km 25+000 lies in 2 schedule segments, so its widths were not assigned."])
    conflict, _ = read_notes(drawing_pdf(["CH. 24+200", "CARRIAGEWAY WIDTH 7.0 m"],
                                         ["CH. 24+800", "CARRIAGEWAY WIDTH 7.5 m"]), "gad.pdf")
    rows, issues = drawing_rows(conflict, SCHEDULE)
    assert rows == []
    assert issues == ["The drawing states 2 different carriageway_m values for segment S1 (7.0 m, 7.5 m), so none was used."]


def test_rotated_pages_are_read_without_a_box():
    notes, issues = read_notes(drawing_pdf(["CH. 24+500", "CARRIAGEWAY WIDTH 7.5 m"], rotation=90), "gad.pdf")
    assert issues == [] and notes[0].values == {"carriageway_m": {Decimal("7.5")}}
    assert notes[0].evidence[0].box is None
