"""API and review screen for normalized package audits."""

from datetime import date
from hashlib import sha256
import logging
import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Path as APIPath, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
import httpx

from app.ingestion import Kind, docling_blocks, grounded_records, table_records
from app.package_models import AuditPackage
from app.package_workflow import PackageWorkflow
from app.ragflow import MAX_PDF, connect, deepdoc_blocks
from app.regulations import Corpus, search
from app.review import DECISION_LABELS, ReviewDecision
from app.rules import RULES

DEMO = Path(__file__).resolve().parent / "demo"
logger = logging.getLogger(__name__)
RunID = Annotated[str, APIPath(pattern=r"^[a-f0-9]{32}$")]


def package_router(templates, db_path: Path) -> APIRouter:
    router = APIRouter()
    workflow = PackageWorkflow(db_path.with_name(f"{db_path.stem}-packages.sqlite3"))

    def get_report(run_id: str) -> dict:
        report = workflow.get(run_id)
        if report is None:
            raise HTTPException(404, "Audit run not found.")
        return report

    def same_origin(request: Request) -> None:
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "Submit from this application.")

    def record(run_id: str, review: ReviewDecision) -> dict:
        try:
            return workflow.review(run_id, review)
        except KeyError as exc:
            raise HTTPException(404, "Audit run not found.") from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    def configured_corpus() -> Corpus | None:
        location = os.environ.get("DPR_CORPUS_PATH")
        return Corpus.model_validate_json(Path(location).read_bytes()) if location else None

    @router.post("/api/audits", status_code=201)
    def start_audit(request: Request, package: AuditPackage):
        same_origin(request)
        return workflow.start(package, configured_corpus())

    @router.get("/api/audits/{run_id}")
    def read_audit(run_id: RunID):
        return get_report(run_id)

    @router.post("/api/audits/{run_id}/review")
    def review_audit(request: Request, run_id: RunID, review: ReviewDecision):
        same_origin(request)
        return record(run_id, review)

    @router.get("/api/regulations/search")
    def search_clauses(query: str, as_of: date, scope: str):
        corpus = configured_corpus()
        return {"corpus": corpus.name if corpus else None,
                "citations": search(corpus, query, as_of, scope) if corpus else []}

    @router.post("/api/extract/{kind}")
    def extract_records(
        request: Request,
        kind: Kind,
        pdf: Annotated[UploadFile, File()],
        ocr: Annotated[bool, Form()] = False,
        use_langextract: Annotated[bool, Form()] = False,
        ragflow_document: Annotated[str | None, Form()] = None,
    ):
        same_origin(request)
        data = pdf.file.read(MAX_PDF + 1)
        if len(data) > MAX_PDF:
            raise HTTPException(413, "PDF exceeds 20 MiB.")
        if not data.startswith(b"%PDF-"):
            raise HTTPException(422, "Upload a PDF.")
        filename = (pdf.filename or "source.pdf").replace("\\", "/").split("/")[-1][:100]
        name = f"{filename or 'source.pdf'} · {sha256(data).hexdigest()[:16]}"
        used: list[Literal["docling", "deepdoc", "langextract"]] = []
        issues = []
        try:
            blocks = docling_blocks(data, name, ocr=ocr)
            used.append("docling")
        except ImportError as exc:
            if not ragflow_document:
                raise HTTPException(503, "Install requirements-extraction.txt to use Docling.") from exc
            blocks = []
        except Exception:
            logger.exception("Docling conversion failed")
            blocks = []
            issues.append("Docling could not read this PDF.")
        records, rejected = table_records(blocks, kind)
        issues.extend(rejected)
        if not records and ragflow_document:
            settings = ("DPR_RAGFLOW_URL", "DPR_RAGFLOW_TOKEN", "DPR_RAGFLOW_DATASET")
            url, token, dataset = (os.environ.get(setting) for setting in settings)
            if not url or not token or not dataset:
                raise HTTPException(503, "Configure the RAGFlow dataset and credentials.")
            try:
                with connect(url, token) as client:
                    fallback = deepdoc_blocks(client, dataset, ragflow_document, data, name)
            except (ValueError, KeyError, TypeError, httpx.HTTPError) as exc:
                raise HTTPException(502, "RAGFlow could not return matching parsed source evidence.") from exc
            used.append("deepdoc")
            records, rejected = table_records(fallback, kind)
            issues.extend(rejected)
            blocks = fallback or blocks
        if not records and use_langextract:
            model = os.environ.get("DPR_OLLAMA_MODEL")
            if not model:
                raise HTTPException(503, "Configure DPR_OLLAMA_MODEL on local Ollama.")
            try:
                records, rejected = grounded_records(blocks, kind, model_id=model)
            except ImportError as exc:
                raise HTTPException(503, "Install requirements-extraction.txt to use LangExtract.") from exc
            except Exception as exc:
                logger.exception("LangExtract failed")
                raise HTTPException(502, "LangExtract could not finish with the configured local model.") from exc
            used.append("langextract")
            issues.extend(rejected)
        if not records and not issues:
            issues.append("No rows matched this input schema.")
        # Partial tables and model-extracted text remain drafts for human verification.
        # Keep proposed rows visible, but leave the verified package field unset.
        return {"field": kind, "candidate_rows": records, "issues": issues, "adapters": used,
                "package_patch": {kind: records if records and not rejected and "langextract" not in used else None}}

    @router.get("/package-audit", response_class=HTMLResponse)
    def package_home(request: Request):
        return templates.TemplateResponse(request=request, name="package.html",
                                          context={"report": None})

    @router.post("/package-audit/demo")
    def demo(request: Request):
        same_origin(request)
        package = AuditPackage.model_validate_json((DEMO / "package.json").read_bytes())
        corpus = Corpus.model_validate_json((DEMO / "corpus.json").read_bytes())
        result = workflow.start(package, corpus)
        return RedirectResponse(request.url_for("package_report", run_id=result["id"]),
                                status_code=303)

    @router.get("/package-audit/{run_id}", response_class=HTMLResponse)
    def package_report(request: Request, run_id: RunID):
        report = get_report(run_id)
        results = {rule.id: [] for rule in RULES}
        for item in report["findings"]:
            results[item["rule_id"]].append(item)
        return templates.TemplateResponse(request=request, name="package.html", context={
            "report": report, "results": results, "rules": RULES, "decisions": DECISION_LABELS,
        })

    @router.post("/package-audit/{run_id}/review")
    def package_review(request: Request, run_id: RunID, review: Annotated[ReviewDecision, Form()]):
        same_origin(request)
        record(run_id, review)
        return RedirectResponse(request.url_for("package_report", run_id=run_id), status_code=303)

    return router
