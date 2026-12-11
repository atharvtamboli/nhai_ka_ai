"""Persistent audit and human approval, adapted from Complyra's review pattern."""

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from threading import RLock
from typing import TypedDict
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context

from app.package_models import AuditPackage
from app.regulations import Corpus, search
from app.review import ReviewDecision
from app.rules import RULES, RULESET_VERSION, validate_package


class AuditState(TypedDict, total=False):
    package: dict
    corpus: dict | None
    report: dict


def run_checks(state: AuditState) -> AuditState:
    package = AuditPackage.model_validate(state["package"])
    findings = validate_package(package)
    contexts = {}
    if state.get("corpus") and package.applicable_on and package.regulatory_scope:
        corpus = Corpus.model_validate(state["corpus"])
        for rule in RULES:
            matches = search(corpus, rule.title, package.applicable_on, package.regulatory_scope,
                             rule_id=rule.id, limit=3)
            if matches:
                contexts[rule.id] = [match.model_dump(mode="json") for match in matches]
    return {"report": {
        "package": package.name,
        "ruleset": RULESET_VERSION,
        "applicable_on": package.applicable_on.isoformat() if package.applicable_on else None,
        "regulatory_scope": package.regulatory_scope,
        "status": "pending_review",
        "findings": [finding.model_dump(mode="json") for finding in findings],
        "regulatory_context": contexts,
        "corpus": state["corpus"]["name"] if state.get("corpus") else None,
    }}


def approval_gate(state: AuditState) -> AuditState:
    review = interrupt({"status": "pending_review"})
    return {"report": {**state["report"], "status": review["decision"], "review": review}}


class PackageWorkflow:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.lock = RLock()
        self.builder = StateGraph(AuditState)
        self.builder.add_node("run_checks", run_checks)
        self.builder.add_node("approval_gate", approval_gate)
        self.builder.add_edge(START, "run_checks")
        self.builder.add_edge("run_checks", "approval_gate")
        self.builder.add_edge("approval_gate", END)

    def start(self, package: AuditPackage, corpus: Corpus | None) -> dict:
        run_id = uuid4().hex
        with self.lock, tracing_context(enabled=False), closing(
            sqlite3.connect(self.db_path, check_same_thread=False)
        ) as connection:
            graph = self.builder.compile(checkpointer=SqliteSaver(connection))
            state = graph.invoke(
                {"package": package.model_dump(mode="json"),
                 "corpus": corpus.model_dump(mode="json") if corpus else None},
                {"configurable": {"thread_id": run_id}},
            )
            return {"id": run_id, **state["report"]}

    def get(self, run_id: str) -> dict | None:
        with self.lock, tracing_context(enabled=False), closing(
            sqlite3.connect(self.db_path, check_same_thread=False)
        ) as connection:
            graph = self.builder.compile(checkpointer=SqliteSaver(connection))
            snapshot = graph.get_state({"configurable": {"thread_id": run_id}})
            report = snapshot.values.get("report")
            return {"id": run_id, **report} if report is not None else None

    def review(self, run_id: str, decision: ReviewDecision) -> dict:
        config = {"configurable": {"thread_id": run_id}}
        # Serialize the read/resume pair within the local single-worker application.
        with self.lock, tracing_context(enabled=False), closing(
            sqlite3.connect(self.db_path, check_same_thread=False)
        ) as connection:
            graph = self.builder.compile(checkpointer=SqliteSaver(connection))
            snapshot = graph.get_state(config)
            if "report" not in snapshot.values:
                raise KeyError(run_id)
            if not snapshot.interrupts:
                raise ValueError("This audit already has a reviewer decision.")
            review = decision.model_dump()
            review["recorded_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            state = graph.invoke(Command(resume=review), config)
            return {"id": run_id, **state["report"]}
