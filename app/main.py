"""Local browser workflows and API for DPR audits."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.audit import Source, audit_package
from app.package_routes import package_router
from app.review import DECISION_LABELS, ReviewDecision, initialize, record_review, review_history

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
SOURCE_LABELS = {"schedule": "Technical schedule", "drawing": "Design drawing"}


def create_app(
    fixture_dir: Path = ROOT / "tests" / "fixtures",
    db_path: Path = ROOT / "data" / "reviews.sqlite3",
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        sources: dict[Source, bytes] = {
            "schedule": (fixture_dir / "schedule.pdf").read_bytes(),
            "drawing": (fixture_dir / "drawing.pdf").read_bytes(),
        }
        application.state.sources = sources
        application.state.audit, application.state.previews = audit_package(sources)
        initialize(db_path)
        yield

    application = FastAPI(title="MargDrishti AI", lifespan=lifespan)
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    application.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=APP_DIR / "templates")

    @application.get("/", response_class=HTMLResponse)
    def index(request: Request):
        audit = request.app.state.audit
        return templates.TemplateResponse(
            request=request,
            name="audit.html",
            context={
                "audit": audit,
                "history": review_history(db_path, audit.id),
                "labels": SOURCE_LABELS,
                "decisions": DECISION_LABELS,
            },
        )

    @application.get("/sources/{source}/highlight.png")
    def highlight(request: Request, source: Source):
        preview = request.app.state.previews.get(source)
        if preview is None:
            raise HTTPException(404, "No unambiguous source highlight.")
        return Response(preview, media_type="image/png")

    @application.get("/sources/{source}/original.pdf")
    def original(request: Request, source: Source):
        return Response(request.app.state.sources[source], media_type="application/pdf")

    @application.post("/audits/{audit_id}/review")
    def submit_review(
        request: Request, audit_id: str, review: Annotated[ReviewDecision, Form()]
    ):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "Review submissions must come from the audit page.")
        audit = request.app.state.audit
        if audit_id != audit.id or audit.status != "fail":
            raise HTTPException(404, "No reviewable discrepancy for this audit.")
        record_review(db_path, audit_id, review)
        return RedirectResponse("/#review", status_code=303)

    application.include_router(package_router(templates, db_path))
    return application


app = create_app()
