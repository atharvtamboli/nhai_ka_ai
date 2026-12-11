from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.regulations import Corpus, search, verify_quote

DEMO = Path(__file__).resolve().parents[1] / "app/demo"
BASE = "http://localhost"
REVIEW = {"reviewer": "Fixture Reviewer", "decision": "confirmed", "rationale": "Checked the source comparisons."}


def test_package_demo_runs_and_resumes_after_restart(tmp_path):
    db = tmp_path / "review.db"
    with TestClient(create_app(db_path=db), base_url=BASE) as client:
        demo = client.post("/package-audit/demo", follow_redirects=False)
        assert demo.status_code == 303
        path = demo.headers["location"]
        pending = client.get(path)
        assert pending.status_code == 200
        assert "Pending review" in pending.text
        assert "Carriageway width mismatch" in pending.text
        run_id = path.rsplit("/", 1)[-1]
        report = client.get(f"/api/audits/{run_id}").json()
        assert report["status"] == "pending_review"
        assert report["regulatory_context"]["DPR-06"][0]["version"] == "2"

    with TestClient(create_app(db_path=db), base_url=BASE) as client:
        path = f"/api/audits/{run_id}/review"
        first = client.post(path, json=REVIEW)
        assert first.status_code == 200, first.text
        assert first.json()["review"]["reviewer"] == REVIEW["reviewer"]
        assert client.post(path, json=REVIEW).status_code == 409

    with TestClient(create_app(db_path=db), base_url=BASE) as client:
        assert client.get(f"/api/audits/{run_id}").json()["status"] == "confirmed"


def test_api_audits_project_owned_package_without_fictional_corpus(tmp_path, monkeypatch):
    monkeypatch.delenv("DPR_CORPUS_PATH", raising=False)
    with TestClient(create_app(db_path=tmp_path / "reviews.db"), base_url=BASE) as client:
        result = client.post("/api/audits", json={"name": "Private package"})
        assert result.status_code == 201
        report = result.json()
        assert report["status"] == "pending_review"
        assert len(report["findings"]) == 15
        assert report["regulatory_context"] == {}


def test_regulatory_retrieval_as_of_scope_and_quote():
    corpus = Corpus.model_validate_json((DEMO / "corpus.json").read_bytes())
    past = search(corpus, "carriageway width", date(2025, 12, 31), "synthetic-demo")
    active = search(corpus, "carriageway width", date(2026, 1, 1), "synthetic-demo")
    assert [c.version for c in past] == ["1"]
    assert [c.version for c in active] == ["2"]
    assert search(corpus, "carriageway width", date(2026, 1, 1), "other") == []
    assert search(corpus, "theatre", date(2026, 1, 1), "synthetic-demo") == []
    assert verify_quote(corpus.clauses[1], active[0].quote)
    assert not verify_quote(corpus.clauses[1], "Every road must be 8 m wide.")
