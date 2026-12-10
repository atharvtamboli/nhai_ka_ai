# Architecture

## Audit flow

```mermaid
flowchart TD
    A["DPR package and document revisions"] --> B["Docling parsing and OCR"]
    B -. "difficult pages" .-> C["DeepDoc fallback"]
    B --> D["Table mapping and LangExtract"]
    C --> D
    D --> E["Normalized records and source evidence"]
    E --> F["Deterministic engineering rules"]
    E --> G["Clause retrieval and applicability checks"]
    F --> H["LangGraph evidence checks and draft findings"]
    G --> H
    H --> I["Engineering review in React"]
    I --> J["PDF and Excel exports with audit history"]
```

1. **Ingest.** Register files by project, document type, revision and checksum. Record the exact revisions selected for each audit run. A re-upload of the same file should reuse its stored revision within the project.
2. **Parse and extract.** Use Docling for text, layout, OCR and table structure. Map regular tables into typed fields and use LangExtract for fields embedded in prose or poorly structured text. Resolve its character spans against the same parsed blocks. Evaluate DeepDoc for pages that fail extraction quality checks.
3. **Normalize.** Convert units and chainages into comparable types. Retain the raw value, original unit, and extraction status. Join by package and stable identity, such as alignment, direction, carriageway, structure ID, and chainage interval as applicable. Route ambiguous matches to review. Preserve station equations and alignment information when converting chainages.
4. **Validate.** Apply versioned, side-effect-free rules to typed records. Store the compared values, units, expected tolerance, and calculation trace. Use `Decimal` and an explicit rounding policy for BOQ arithmetic. Treat absent or unverifiable inputs as inconclusive.
5. **Verify evidence.** For observed discrepancies, resolve both sides to source records. For regulatory findings, verify the quoted clause against its source and confirm the edition, applicable date and project context. Keep uncertain citations in a review queue. The LLM may explain a rule result from its evidence.
6. **Review and export.** LangGraph coordinates the stages and pauses for authorized reviewer actions. The UI opens the matching page and highlight, captures the decision and rationale, and retains the original draft. Export the approved snapshot with source references and run metadata.

## Proposed contracts

| Record | Minimum fields |
| --- | --- |
| Document revision | Project and document IDs, revision label, type, checksum and storage reference |
| Evidence reference | Document revision, one-based page number, original text or cell value, table/cell or drawing label when present, bounding box and coordinate metadata when available |
| Engineering record | Type and stable match keys, original and normalized values, unit, evidence IDs and extraction status |
| Rule result | Rule ID and version, status (`pass`, `fail`, `inconclusive` or `not_applicable`), input IDs, calculation or comparison trace, evidence IDs and optional clause ID |
| Clause version | Issuer, publication and clause IDs, edition, effective dates, applicability criteria, amendment and supersession links, source page and verified text |
| Finding and review event | Run and rule result IDs, severity, evidence and optional citation, reviewer action, actor, timestamp and rationale |

Use normalized page coordinates with a documented origin and page rotation when passing bounding boxes to PDF.js. Keep the original parser coordinates for diagnosis. Only draw a box when the reference can be mapped to the page. Preserve page and table references for evidence that lacks a reliable box. Snapshot document revisions, schema and rule versions, and corpus revision per run so findings can be reproduced after any of these change.

## Proposed stack

| Layer | Technology |
| --- | --- |
| Review UI | React, TypeScript, Tailwind CSS and PDF.js |
| API and contracts | FastAPI, Python and Pydantic v2 |
| Workflow and extraction | LangGraph, Docling and LangExtract with local Ollama or an authorized provider |
| Engineering checks | Python, `Decimal`, and Pandas where useful for tabular processing |
| Data and retrieval | PostgreSQL for audit records, protected local file storage for the prototype, Qdrant and Sentence Transformers for the regulatory retrieval phase |
| Exports and tests | ReportLab, OpenPyXL, Pytest and Playwright |

Run locally for the first demo. Use separate project roles for uploading, reviewing and exporting, based on the foundation's authorization model. Keep source documents, model traces, OCR caches and generated evidence within the approved environment.
