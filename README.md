# MargDrishti AI

MargDrishti AI is a proposed engineering review tool for National Highways Authority of India (NHAI) Detailed Project Reports (DPRs). A DPR package can describe the same road segment or structure across a narrative report, technical schedules, drawings and a Bill of Quantities (BOQ). Reviewers need to reconcile those sources and check the applicable engineering requirements before approving a finding.

**Status** · The first local milestone is available. The broader platform is described in the [roadmap](ROADMAP.md).

## Run the width audit locally

Use Python 3.11 from the repository root.

On Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app
```

On macOS or Linux:

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app
```

Open [the local audit](http://127.0.0.1:8000). The app reads the bundled schedule and drawing, compares their widths at km 24+500, and displays the highlighted measurements side by side. Select either image for the full-size highlight or use **Original PDF** to inspect the underlying document.

Enter a reviewer name, select a decision, and enter a rationale. The decision history is saved in the local SQLite file at `data/reviews.sqlite3` and persists across restarts. The reviewer name is self-entered. This milestone uses a fixed, born-digital synthetic package and local PDFium extraction. The upstream adapters and authenticated review workflow are planned.

## What the prototype will demonstrate

1. Ingest a DPR package and extract technical schedule rows, BOQ line items, and visible annotations from PDF drawings.
2. Normalize engineering values while retaining the original wording, page, table or drawing reference, and highlight region where available.
3. Validate technical schedules and compare matching records across documents. Recompute BOQ arithmetic and flag missing, ambiguous or inconsistent data.
4. Retrieve applicable IRC, MoRTH and NHAI clauses from an authorized, versioned corpus when a finding requires a regulatory citation.
5. Let an engineering reviewer confirm, revise, reject or request clarification, then export a PDF or Excel report with traceable evidence and review history.

The system uses an existing language model to extract and explain information. Versioned Python rules perform comparisons and calculations. An engineering reviewer decides which findings are issued.

## Example finding

A synthetic technical schedule lists a carriageway width of **7.0 m** at **km 24+500**, while drawing GAD-04 marks **7.5 m** at the same chainage. The comparison rule reports a **0.5 m discrepancy**, points to both source regions, and asks the reviewer to reconcile the revisions. Regulatory applicability remains pending until a verified clause is available.

## Start here

| Document | What it covers |
| --- | --- |
| [Architecture](ARCHITECTURE.md) | Pipeline, data contracts, reviewer workflow and proposed stack |
| [Upstream integrations](INTEGRATIONS.md) | Six candidate repositories, reuse strategy and verification gates |
| [Implementation roadmap](ROADMAP.md) | Phases 0–5, priorities, acceptance criteria and demo sequence |
| [Contributing](CONTRIBUTING.md) | How to start development and work with test data |

See [Contributing](CONTRIBUTING.md#test-the-width-audit) for test and fixture-generation commands.
