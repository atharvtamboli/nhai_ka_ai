import json
import os
from contextlib import closing
from decimal import Decimal
from io import BytesIO

from fastapi.testclient import TestClient
import httpx
import pytest

from app.ingestion import Block, docling_blocks, grounded_records, table_records
from app.main import create_app
from app.package_models import EvidenceRef
from app.ragflow import deepdoc_blocks

ROWS = [
    ["Alignment", "Segment ID", "Start chainage", "End chainage",
     "Carriageway width (m)", "Shoulder width (m)"],
    ["Main", "S01", "24+000", "24+500", "7.0", "2.0"],
]
PDF = b"%PDF-1.7 synthetic HTTP fixture"


def test_repeated_reordered_headers_and_indian_grouping():
    ref = EvidenceRef(document="BOQ", page=2, box=(10, 20, 100, 50))
    rows = [
        ["Volume III • Bill of quantities"],
        ["Section", "Line number", "Item no.", "Unit of measure", "Qty", "Rate (INR)", "Amount (INR)"],
        ["Earthworks", "1", "E01", "m3", "1,250.0", "INR 100.00", "₹ 1,25,000.00"],
        ["Section", "Item no.", "Line number", "Qty", "Unit of measure", "Amount (INR)", "Rate (INR)"],
        ["Earthworks", "E02", "2", "1,00,000", "m3", "5,00,000.00", "5"],
    ]
    records, issues = table_records([Block("BOQ", [ref], rows)], "boq_lines")
    assert not issues
    assert [(row.item_code, row.line_id, row.quantity, row.amount) for row in records] == [
        ("E01", "1", 1250, 125000), ("E02", "2", 100000, 500000),
    ]
    assert all(row.evidence == [ref] for row in records)


def test_docling_table_maps_values_and_preserves_provenance():
    refs = [EvidenceRef(document="schedule.pdf", page=1, box=(10, 20, 100, 40))]
    records, issues = table_records([Block("Schedule", refs, ROWS)], "schedule")
    assert issues == []
    assert records[0].start_m == 24000
    assert records[0].end_m == 24500
    assert str(records[0].carriageway_m) == "7.0"
    assert records[0].evidence == refs


def test_extract_route_quarantines_partially_mapped_tables(tmp_path, monkeypatch):
    monkeypatch.setattr("app.package_routes.docling_blocks", lambda *args, **opts: [
        Block("Schedule", [], [*ROWS, ["", "S02", "24+500", "25+000", "7", "2"]])
    ])
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url="http://localhost") as client:
        result = client.post("/api/extract/schedule", files={"pdf": ("schedule.pdf", PDF, "application/pdf")})
        assert result.status_code == 200
        report = result.json()
        assert report["adapters"] == ["docling"]
        assert len(report["candidate_rows"]) == 1
        assert report["package_patch"] == {"schedule": None}
        assert "alignment" in report["issues"][0]


@pytest.mark.parametrize("id_field", ["id", "chunk_id"])
def test_deepdoc_fallback_checks_document_identity_and_maps_chunk(id_field):
    html = "<table>" + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>"
                               for row in ROWS) + "</table>"

    def service(request):
        assert request.headers["Authorization"] == "Bearer test-token"
        if request.url.path.endswith("/chunks"):
            assert request.url.params["page"] == "1"
            return httpx.Response(200, json={"code": 0, "data": {"total": 1, "chunks": [
                {id_field: "99", "content": html, "positions": [[2, 10, 100, 20, 40]]}
            ]}})
        assert request.url.path == "/api/v1/datasets/22/documents/33"
        return httpx.Response(200, content=PDF)

    with httpx.Client(base_url="http://localhost", headers={"Authorization": "Bearer test-token"},
                      transport=httpx.MockTransport(service)) as client:
        blocks = deepdoc_blocks(client, "22", "33", PDF, "schedule.pdf")
        records, issues = table_records(blocks, "schedule")
        assert issues == []
        assert records[0].evidence[0].page == 2
        assert records[0].evidence[0].box == (10, 20, 100, 40)
        with pytest.raises(ValueError, match="differs"):
            deepdoc_blocks(client, "22", "33", b"another PDF", "schedule.pdf")


def test_langextract_runtime_keeps_only_exact_source_matches(monkeypatch):
    pytest.importorskip("langextract")
    import requests

    row = "alignment: Main; segment_id: S01; start_m: 24+000; end_m: 24+500; carriageway_m: 7.0"
    invented = "alignment: Hidden; segment_id: XX9; start_m: 97+450; end_m: 99+889"

    def ollama(url, *, json, **kwargs):
        assert url == "http://127.0.0.1:11434/api/generate"
        assert json["model"] == "test-model"
        assert json["options"]["temperature"] == 0.0
        assert "Drawing notes" not in json["prompt"]
        return response

    response = requests.Response()
    response.status_code = 200
    output = {"extractions": [{"record": row}, {"record": invented}]}
    response._content = json.dumps({"done": True, "response": json.dumps(output)}).encode()
    monkeypatch.setattr(requests, "post", ollama)
    ref = EvidenceRef(document="schedule.pdf", page=1)
    records, issues = grounded_records([Block("Drawing notes", []), Block(row, [ref])],
                                       "schedule", model_id="test-model")
    assert [record.segment_id for record in records] == ["S01"]
    assert records[0].evidence[0].text == row
    assert any("exact source grounding" in issue for issue in issues)


@pytest.mark.skipif(os.environ.get("DPR_TEST_DOCLING") != "1", reason="Requires Docling model weights")
@pytest.mark.parametrize("scan", [False, True], ids=["digital", "scan"])
def test_docling_runtime_extracts_a_synthetic_pdf_table(scan):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

    pdf = BytesIO()
    document = SimpleDocTemplate(pdf, pagesize=landscape(A4))
    table = Table(ROWS, colWidths=[95, 95, 110, 110, 140, 130], rowHeights=32)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    document.build([table])
    data = pdf.getvalue()
    if scan:
        import pypdfium2 as pdfium

        raster = BytesIO()
        with pdfium.PdfDocument(data) as source:
            source[0].render(scale=3).to_pil().convert("RGB").save(raster, "PDF", resolution=216)
        data = raster.getvalue()
    records, issues = table_records(docling_blocks(data, "schedule.pdf", ocr=scan), "schedule")
    assert issues == []
    assert [(row.segment_id, row.start_m) for row in records] == [("S01", 24000)]
    assert records[0].evidence[0].box is not None


@pytest.mark.skipif(os.environ.get("DPR_TEST_DOCLING") != "1", reason="Requires Docling model weights")
def test_docling_runtime_extracts_mixed_multipage_schedule():
    import pypdfium2 as pdfium
    from reportlab.lib import colors
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Table, TableStyle

    size = (1000, 500)
    scanned = BytesIO()
    digital = BytesIO()

    def draw_table(page, data):
        table = Table(data, colWidths=[150] * len(data[0]), rowHeights=36)
        table.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                                   ("FONTSIZE", (0, 0), (-1, -1), 11),
                                   ("GRID", (0, 0), (-1, -1), 1, colors.black)]))
        _, height = table.wrapOn(page, *size)
        table.drawOn(page, 36, 400 - height)

    scan_page = canvas.Canvas(scanned, pagesize=size)
    draw_table(scan_page, [ROWS[0], ["Main", "S02", "24+500", "25+000", "7.0", "2.0"]])
    scan_page.save()
    with pdfium.PdfDocument(scanned.getvalue()) as source, closing(source[0]) as page:
        with closing(page.render(scale=3)) as bitmap:
            raster = bitmap.to_pil().convert("RGB")

    pdf = canvas.Canvas(digital, pagesize=size)
    pdf.setFont("Helvetica-Bold", 22)
    pdf.drawString(36, 430, "Detailed Project Report / Schedule annex")
    draw_table(pdf, [["Volume", "Revision", "Section"], ["DPR", "A", "Road works"]])
    pdf.showPage()
    headers = ["Shoulder width (m)", "End chainage", "Alignment", "Segment ID", "Start chainage", "Carriageway width (m)"]
    draw_table(pdf, [headers, ["2.0", "24+500", "Main", "S01", "24+000", "7.5"]])
    pdf.showPage()
    pdf.drawInlineImage(raster, 0, 0, *size)
    pdf.save()

    blocks = docling_blocks(digital.getvalue(), "annex.pdf", ocr=True)
    records, issues = table_records(blocks, "schedule")
    assert not issues
    assert [(r.segment_id, r.start_m, r.carriageway_m) for r in records] == [
        ("S01", 24000, Decimal("7.5")), ("S02", 24500, Decimal("7.0")),
    ], [block.rows for block in blocks if block.rows]
    assert [{ref.page for ref in record.evidence} for record in records] == [{2}, {3}]
    assert all(any(ref.box for ref in record.evidence) for record in records)


def test_extract_route_uses_configured_deepdoc_fallback(tmp_path, monkeypatch):
    html = "<table>" + "".join("<tr>" + "".join(f"<td>{value}</td>" for value in row) + "</tr>"
                               for row in ROWS) + "</table>"

    def service(request):
        if request.url.path.endswith("/chunks"):
            return httpx.Response(200, json={"code": 0, "data": {"chunks": [
                {"id": "44", "content": html, "positions": [[1, 10, 100, 20, 40]]}
            ]}})
        return httpx.Response(200, content=PDF)

    monkeypatch.setattr("app.package_routes.docling_blocks", lambda *args, **opts: [])
    monkeypatch.setenv("DPR_RAGFLOW_URL", "http://localhost")
    monkeypatch.setenv("DPR_RAGFLOW_TOKEN", "test")
    monkeypatch.setenv("DPR_RAGFLOW_DATASET", "22")
    monkeypatch.setattr("app.package_routes.connect", lambda url, token: httpx.Client(
        base_url=url, transport=httpx.MockTransport(service)
    ))
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url="http://localhost") as client:
        report = client.post(
            "/api/extract/schedule", data={"ragflow_document": "33"},
            files={"pdf": ("schedule.pdf", PDF, "application/pdf")},
        ).json()
    assert report["adapters"] == ["docling", "deepdoc"]
    assert report["package_patch"]["schedule"][0]["evidence"][0]["box"] == [10, 20, 100, 40]
