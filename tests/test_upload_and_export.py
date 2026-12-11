"""Upload PDFs, check the extracted rows, run the audit and export the report."""

from io import BytesIO
import json

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pypdfium2 as pdfium
import pytest

from app.ingestion import Block
from app.main import create_app
from app.package_models import EvidenceRef
from pdfs import SCHEDULE_COLUMNS, SCHEDULE_ROWS, drawing_pdf, table_pdf

BASE_URL = "http://localhost"
ORIGIN = {"Origin": BASE_URL}
DRAWING_ROWS = [["Main", "S1", "24+000", "25+000", "7.5", "1.5"], SCHEDULE_ROWS[1]]
REVIEW = {"reviewer": "Test Engineer", "decision": "confirmed", "rationale": "Reconcile S1 with the drawing."}


def stand_in(rows):
    """A PDF stand-in whose table the fake Docling below returns."""
    return b"%PDF-|" + json.dumps(rows).encode()


def fake_docling(data, name, *, ocr):
    if b"|" not in data[:6]:
        return []
    rows = json.loads(data.split(b"|", 1)[1])
    return [Block("table", [EvidenceRef(document=name, page=1)], rows)]


def no_docling(data, name, *, ocr):
    raise ImportError("docling")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("app.package_routes.docling_blocks", fake_docling)
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url=BASE_URL) as test_client:
        yield test_client


def upload(client, files, **fields):
    return client.post("/package-audit/upload", headers=ORIGIN, follow_redirects=False,
                       data={"name": "NH test package", **fields},
                       files={kind: (f"{kind}.pdf", data, "application/pdf") for kind, data in files.items()})


def audit(client, draft_url, include=()):
    return client.post(f"{draft_url}/audit", headers=ORIGIN, data={"include": list(include)},
                       follow_redirects=False)


def report_for(client, files, include=(), **fields):
    draft_url = upload(client, files, **fields).headers["location"]
    run_url = audit(client, draft_url, include).headers["location"]
    return client.get("/api/audits/" + run_url.rsplit("/", 1)[1]).json()


def findings(report, rule_id):
    return [(item["status"], item["message"]) for item in report["findings"] if item["rule_id"] == rule_id]


PACKAGE = {"schedule": stand_in([SCHEDULE_COLUMNS, *SCHEDULE_ROWS]),
           "drawing": stand_in([SCHEDULE_COLUMNS, *DRAWING_ROWS])}


def test_upload_shows_rows_then_audits_them(client):
    home = client.get("/package-audit")
    assert 'name="schedule"' in home.text and "Read the PDFs" in home.text
    saved = upload(client, PACKAGE)
    assert saved.status_code == 303
    draft_url = saved.headers["location"]
    page = client.get(draft_url)
    assert page.status_code == 200
    assert page.text.count("Included") == 2 and "24000" in page.text and "Run the 15 checks" in page.text
    draft = client.get("/api/drafts/" + draft_url.rsplit("/", 1)[1]).json()
    assert draft["documents"]["schedule"]["verified"] is True
    assert draft["documents"]["drawing"]["filename"] == "drawing.pdf"
    assert len(draft["documents"]["drawing"]["sha256"]) == 64

    started = audit(client, draft_url)
    assert started.status_code == 303
    run_url = started.headers["location"]
    report = client.get(run_url)
    assert "NH test package" in report.text and "PDF report" in report.text and "Excel report" in report.text
    data = client.get("/api/audits/" + run_url.rsplit("/", 1)[1]).json()
    assert [status for status, _ in findings(data, "DPR-06")] == ["fail", "pass"]
    # A second submission opens the same audit, and the draft now links to it.
    assert audit(client, draft_url).headers["location"] == run_url
    assert "Open the audit report" in client.get(draft_url).text


def test_settings_from_the_form_reach_the_audit(client):
    report = report_for(client, PACKAGE, dimension_tolerance_m="0.5", continuous_alignments="Main",
                        applicable_on="2026-10-01", regulatory_scope="synthetic-demo")
    assert [status for status, _ in findings(report, "DPR-06")] == ["pass", "pass"]
    assert report["applicable_on"] == "2026-10-01" and report["regulatory_scope"] == "synthetic-demo"


def test_a_partly_read_table_waits_for_the_reviewer(client):
    partial = stand_in([SCHEDULE_COLUMNS, *DRAWING_ROWS, ["", "S3", "26+000", "27+000", "7", "2"]])
    draft_url = upload(client, {"schedule": PACKAGE["schedule"], "drawing": partial}).headers["location"]
    page = client.get(draft_url).text
    assert "I compared these rows with the source." in page and "alignment" in page
    left_out = client.get("/api/audits/" + audit(client, draft_url).headers["location"].rsplit("/", 1)[1]).json()
    after = client.get(draft_url).text
    assert after.count("Included") == 1 and after.count("Left out") == 1
    assert findings(left_out, "DPR-06") == [("inconclusive", "Expected one matching segment in each source.")] * 2

    accepted = report_for(client, {"schedule": PACKAGE["schedule"], "drawing": partial}, include=["drawing"])
    assert [status for status, _ in findings(accepted, "DPR-06")] == ["fail", "pass"]


def test_without_docling_tables_are_read_from_the_text_layer_and_wait_for_review(tmp_path, monkeypatch):
    monkeypatch.setattr("app.package_routes.docling_blocks", no_docling)
    files = {"schedule": table_pdf([SCHEDULE_COLUMNS, *SCHEDULE_ROWS]),
             "drawing": table_pdf([SCHEDULE_COLUMNS, *DRAWING_ROWS], title="Drawing register")}
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url=BASE_URL) as client:
        draft_url = upload(client, files).headers["location"]
        draft = client.get("/api/drafts/" + draft_url.rsplit("/", 1)[1]).json()
        for document in draft["documents"].values():
            assert document["adapters"] == ["text layer"] and document["verified"] is False
            assert len(document["rows"]) == 2 and document["rows"][0]["evidence"][0]["box"]
        refused = audit(client, draft_url)
        assert refused.status_code == 422 and "Include at least one table" in refused.text
        run_url = audit(client, draft_url, ["schedule", "drawing"]).headers["location"]
        report = client.get("/api/audits/" + run_url.rsplit("/", 1)[1]).json()
        assert [status for status, _ in findings(report, "DPR-06")] == ["fail", "pass"]
        # The API route keeps saying what to install.
        direct = client.post("/api/extract/schedule", files={"pdf": ("s.pdf", files["schedule"], "application/pdf")})
        assert direct.status_code == 503


def test_the_demo_package_reports_its_four_planted_defects(tmp_path, monkeypatch):
    from scripts.make_demo_package import demo_package

    monkeypatch.setattr("app.package_routes.docling_blocks", no_docling)
    files = demo_package()
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url=BASE_URL) as client:
        report = report_for(client, files, include=list(files), continuous_alignments="Main")
    failed = sorted((item["rule_id"], *item["key"]) for item in report["findings"] if item["status"] == "fail")
    assert failed == [("DPR-04", "Main", "S2", "S3"), ("DPR-06", "Main", "S1"),
                      ("DPR-12", "Earthwork", "2"), ("DPR-13", "Earthwork")]


def test_widths_annotated_on_a_drawing_are_offered_for_review(client):
    drawing = drawing_pdf(["CROSS SECTION AT CH. 24+500", "CARRIAGEWAY WIDTH 7500 mm", "SHOULDER 1.5 m"],
                          ["CROSS SECTION AT CH. 25+400", "CARRIAGEWAY WIDTH 7000 mm"],
                          ["CROSS SECTION AT CH. 31+000", "CARRIAGEWAY WIDTH 7000 mm"])
    files = {"schedule": PACKAGE["schedule"], "drawing": drawing}
    draft_url = upload(client, files).headers["location"]
    document = client.get("/api/drafts/" + draft_url.rsplit("/", 1)[1]).json()["documents"]["drawing"]
    assert document["adapters"] == ["docling", "annotations"] and document["verified"] is False
    assert document["issues"] == ["No schedule segment covers km 31+000."]
    assert [(row["segment_id"], row["carriageway_m"]) for row in document["rows"]] == [("S1", "7.5"), ("S2", "7.0")]

    report = report_for(client, files, include=["drawing"])
    assert [status for status, _ in findings(report, "DPR-06")] == ["fail", "pass"]
    failed = next(item for item in report["findings"] if item["rule_id"] == "DPR-06" and item["status"] == "fail")
    assert "CARRIAGEWAY WIDTH 7500 mm" in [ref["text"] for ref in failed["evidence"]]
    # Bounds are not stated on a cross-section, so the bounds check stays open instead of failing.
    assert {status for status, _ in findings(report, "DPR-05")} <= {"inconclusive", "pass"}


@pytest.mark.parametrize("files, fields, status, message", [
    ({}, {}, 422, "Choose at least one PDF."),
    ({"schedule": b"not a pdf"}, {}, 422, "Technical schedule segments: Upload a PDF."),
    (PACKAGE, {"applicable_on": "soon"}, 422, "Check these package settings: applicable_on."),
    (PACKAGE, {"name": "   "}, 422, "Check these package settings: name."),
])
def test_upload_problems_return_to_the_form(client, files, fields, status, message):
    response = upload(client, files, **fields)
    assert response.status_code == status
    assert message in response.text and "Read the PDFs" in response.text


def test_upload_guards(client):
    assert upload(client, PACKAGE, dimension_tolerance_m="-1").status_code == 422
    foreign = {"Origin": "http://elsewhere.example"}
    files = {"schedule": ("s.pdf", PACKAGE["schedule"], "application/pdf")}
    assert client.post("/package-audit/upload", headers=foreign, data={"name": "x"}, files=files).status_code == 403
    draft_url = upload(client, PACKAGE).headers["location"]
    assert client.post(f"{draft_url}/audit", headers=foreign).status_code == 403
    assert client.get("/package-audit/drafts/" + "0" * 32).status_code == 404
    assert client.post("/package-audit/drafts/" + "0" * 32 + "/audit", headers=ORIGIN).status_code == 404
    empty = upload(client, {"schedule": stand_in([["item"], ["1"]])}).headers["location"]
    assert "No rows matched this input schema." in client.get(empty).text
    assert audit(client, empty, ["schedule"]).status_code == 422


def test_drafts_survive_a_restart(tmp_path, monkeypatch):
    monkeypatch.setattr("app.package_routes.docling_blocks", no_docling)
    files = {"schedule": table_pdf([SCHEDULE_COLUMNS, *SCHEDULE_ROWS]),
             "drawing": table_pdf([SCHEDULE_COLUMNS, *DRAWING_ROWS], title="Drawing register")}
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url=BASE_URL) as client:
        draft_url = upload(client, files).headers["location"]
        draft_id = draft_url.rsplit("/", 1)[-1]
        run_url = audit(client, draft_url, list(files)).headers["location"]
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url=BASE_URL) as client:
        assert "S1" in client.get(draft_url).text
        assert audit(client, draft_url).headers["location"] == run_url
        run_id = run_url.rsplit("/", 1)[-1]
        page = client.get(run_url)
        report = client.get(f"/api/audits/{run_id}").json()
        failure_index, failure = next((i, item) for i, item in enumerate(report["findings"])
                                      if item["rule_id"] == "DPR-06" and item["status"] == "fail")
        for kind, data in files.items():
            source_url = f"/api/drafts/{draft_id}/sources/{kind}.pdf"
            assert f"{source_url}#page=1" in page.text
            source = client.get(source_url)
            assert source.content == data and source.headers["content-type"] == "application/pdf"
            index = next(i for i, ref in enumerate(failure["evidence"]) if ref["document"].startswith(f"{kind}.pdf"))
            highlight_url = f"/api/audits/{run_id}/highlights/{failure_index}/{index}.png"
            assert highlight_url in page.text
            assert client.get(highlight_url).content.startswith(b"\x89PNG")
        assert client.get(f"/api/drafts/{draft_id}/sources/boq_lines.pdf").status_code == 404


def pdf_text(data):
    with pdfium.PdfDocument(data) as document:
        return "\n".join(page.get_textpage().get_text_range() for page in document)


def sheet_rows(data, name, **options):
    return list(load_workbook(BytesIO(data))[name].iter_rows(values_only=True, **options))


def test_exports_agree_with_the_audit_before_and_after_review(client):
    run_id = client.post("/package-audit/demo", headers=ORIGIN, follow_redirects=False).headers["location"][-32:]
    report = client.get(f"/api/audits/{run_id}").json()

    pdf = client.get(f"/api/audits/{run_id}/export.pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"] == f'attachment; filename="dpr-audit-{run_id[:12]}.pdf"'
    text = pdf_text(pdf.content)
    assert report["package"] in text and "Pending review" in text and run_id in text

    xlsx = client.get(f"/api/audits/{run_id}/export.xlsx")
    assert xlsx.headers["content-disposition"].endswith('.xlsx"')
    rows = sheet_rows(xlsx.content, "Findings", min_row=2)
    assert [(row[1], row[3] or "", row[4].lower(), row[5]) for row in rows] == [
        (item["rule_id"], " / ".join(map(str, item["key"])), item["status"], item["message"])
        for item in report["findings"]]
    counts = {row[0]: row[2:5] for row in sheet_rows(xlsx.content, "Summary", min_row=15)}
    for rule_id in {item["rule_id"] for item in report["findings"]}:
        statuses = [item["status"] for item in report["findings"] if item["rule_id"] == rule_id]
        assert counts[rule_id] == tuple(statuses.count(status) for status in ("pass", "fail", "inconclusive"))
    evidence = sum(len(item["evidence"]) for item in report["findings"])
    assert len(sheet_rows(xlsx.content, "Evidence", min_row=2)) == evidence
    contexts = sum(len(items) for items in report["regulatory_context"].values())
    assert contexts and len(sheet_rows(xlsx.content, "Regulatory context", min_row=2)) == contexts

    assert client.post(f"/package-audit/{run_id}/review", data=REVIEW, headers=ORIGIN,
                       follow_redirects=False).status_code == 303
    reviewed = pdf_text(client.get(f"/api/audits/{run_id}/export.pdf").content)
    assert "Confirmed discrepancy" in reviewed and "Test Engineer" in reviewed and REVIEW["rationale"] in reviewed
    summary = dict(row[:2] for row in sheet_rows(client.get(f"/api/audits/{run_id}/export.xlsx").content,
                                                 "Summary", min_row=2, max_row=12))
    assert "Test Engineer" in summary.values() and "Confirmed discrepancy" in summary.values()


def test_exported_text_cannot_act_as_a_formula_or_markup(client):
    rows = [SCHEDULE_COLUMNS, ["=HYPERLINK(\"http://x\")", "<b>S1</b>", "24+000", "25+000", "7.0", "1.5"]]
    run_url = audit(client, upload(client, {"schedule": stand_in(rows)}, name="=1+1").headers["location"])
    run_id = run_url.headers["location"][-32:]
    workbook = load_workbook(BytesIO(client.get(f"/api/audits/{run_id}/export.xlsx").content))
    cells = [cell for sheet in workbook for row in sheet.iter_rows() for cell in row if cell.value is not None]
    assert any(str(cell.value).startswith("=") for cell in cells)
    assert all(cell.data_type != "f" for cell in cells)
    assert "<b>S1</b>" in pdf_text(client.get(f"/api/audits/{run_id}/export.pdf").content)


def test_export_of_unknown_audits_and_formats(client):
    assert client.get("/api/audits/" + "0" * 32 + "/export.pdf").status_code == 404
    run_id = client.post("/package-audit/demo", headers=ORIGIN, follow_redirects=False).headers["location"][-32:]
    assert client.get(f"/api/audits/{run_id}/export.docx").status_code == 422
