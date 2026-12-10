from fastapi.testclient import TestClient
import pytest

from app.main import create_app

BASE_URL = "http://localhost"
REVIEW = {
    "reviewer": "Test Engineer",
    "decision": "confirmed",
    "rationale": "Reconcile the technical schedule with GAD-04.",
}


def test_audit_page_and_both_sources(tmp_path):
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url=BASE_URL) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "Carriageway width mismatch" in page.text
        assert "0.5 m" in page.text
        for source, value in (("schedule", "7.0 m"), ("drawing", "7.5 m")):
            path = f"/sources/{source}/highlight.png"
            assert path in page.text
            assert value in page.text
            preview = client.get(path)
            assert preview.headers["content-type"] == "image/png"
            assert preview.content.startswith(b"\x89PNG")
            assert client.get(f"/sources/{source}/original.pdf").content.startswith(b"%PDF")


def test_decisions_are_appended_and_survive_restart(tmp_path):
    db_path = tmp_path / "review.db"
    app = create_app(db_path=db_path)
    with TestClient(app, base_url=BASE_URL) as client:
        path = f"/audits/{app.state.audit.id}/review"
        first = client.post(path, data=REVIEW, headers={"Origin": BASE_URL}, follow_redirects=False)
        assert first.status_code == 303
        assert first.headers["location"] == "/#review"
        assert client.post(
            path,
            data={**REVIEW, "decision": "clarification_requested", "rationale": "Check revision B."},
            follow_redirects=False,
        ).status_code == 303

    with TestClient(create_app(db_path=db_path), base_url=BASE_URL) as client:
        page = client.get("/").text
        assert page.count("Test Engineer") == 2
        assert page.index("Check revision B.") < page.index(REVIEW["rationale"])
        assert page.count('datetime="') == 2


@pytest.mark.parametrize(
    ("changes", "origin", "expected"),
    [
        ({"reviewer": "  "}, BASE_URL, 422),
        ({"rationale": "  "}, BASE_URL, 422),
        ({"decision": "approved"}, BASE_URL, 422),
        ({}, "http://other.local", 403),
    ],
)
def test_invalid_decisions_are_not_recorded(tmp_path, changes, origin, expected):
    app = create_app(db_path=tmp_path / "review.db")
    with TestClient(app, base_url=BASE_URL) as client:
        response = client.post(
            f"/audits/{app.state.audit.id}/review",
            data={**REVIEW, **changes},
            headers={"Origin": origin},
        )
        assert response.status_code == expected
        assert "No decisions recorded." in client.get("/").text
