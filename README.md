# MargDrishti AI

MargDrishti AI is a proposed engineering review tool for National Highways Authority of India (NHAI) Detailed Project Reports (DPRs). A DPR package can describe the same road segment or structure across a narrative report, technical schedules, drawings and a Bill of Quantities (BOQ). Reviewers need to reconcile those sources and check the applicable engineering requirements before approving a finding.

**Status** · This repository contains the initial blueprint. Implementation starts with the [roadmap](ROADMAP.md).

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

The first development milestone is a local audit of a synthetic schedule and drawing with one seeded mismatch, two clickable evidence regions, and a recorded reviewer decision.
