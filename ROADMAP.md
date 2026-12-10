# Implementation roadmap

P0 is the prototype's core path. P1 enriches the demo after the core path is stable. Start with one synthetic DPR package and one end-to-end check before widening coverage.

| Phase | Priority | Work | Acceptance criteria |
| --- | --- | --- | --- |
| 0. Foundation | P0 | Inspect Complyra and pin an integration candidate. Confirm upstream license and model terms. Survey any authorized sample DPRs locally. Define the Pydantic contracts and label a synthetic package with known values and discrepancies. | Foundation starts locally, roles and an approval pause are exercised, and fixtures and expected outputs are documented. |
| 1. Document intelligence | P0 | Extract a technical schedule, BOQ and drawing annotation with Docling plus LangExtract as needed. Normalize units and chainages and map evidence regions to the PDF viewer. | A born-digital and a scanned fixture yield expected typed records and source references. Malformed or ungrounded values reach review as inconclusive. |
| 2. Engineering checks | P0 | Ship technical schedule validation and cross-document consistency first. Add BOQ arithmetic, duplicate detection and quantity checks. Expand toward 15 meaningful rules after the first workflow passes. | Golden fixtures include normal, discrepancy, missing and ambiguous cases. A seeded width mismatch shows both source regions and the difference. A seeded BOQ total error has a reproducible calculation trace. |
| 3. Regulatory evidence | P1 | Index authorized IRC, MoRTH and NHAI sources by clause and version. Add hybrid retrieval, effective-date and applicability filters, and quote verification. | A versioned fixture resolves to the version applicable on the selected date. Unsupported citations and uncertain scope produce review items. |
| 4. Reviewer workspace and exports | P0 for core workflow | Connect package upload, extraction status, findings with PDF evidence, reviewer decisions and report export. Start the review screen during Phase 2 so the core flow can ship independently of Phase 3. | A reviewer can open the evidence, record a decision, and export a PDF and Excel report that agree with the approved audit snapshot. Review history records the actor, time and rationale. |
| 5. Evaluation and demo | P0 | Score labeled fixtures and available authorized samples. Prepare the concept note, architecture, approved example reports and a recorded demo. | Report field-level extraction accuracy, finding precision and recall, citation correctness where enabled, and runtime per package. Include corpus size, fixture coverage and known failure cases. |

## Rule backlog

The first rules should check for missing required schedule fields, invalid chainage ranges, overlapping ranges, gaps where continuous coverage is expected, conflicting segment bounds, carriageway width mismatch, shoulder width mismatch, bridge ID mismatch, culvert ID mismatch, inconsistent structure dimensions, missing structure entries, BOQ line extension errors, BOQ subtotal errors, duplicate BOQ lines and conflicting quantities across documents. Use fixture values and expert-reviewed applicability criteria before encoding any standards-derived threshold.

## First implementation pull request

- Create synthetic schedule and drawing PDFs around km 24+500 with an expected carriageway width mismatch.
- Implement the shared evidence and engineering record contracts, including an explicit state for ambiguous source data.
- Read the width and chainage from both documents, compare them with a versioned Python rule, and return a finding that points to both source pages.
- Test one matching pair, one mismatch and one missing or ambiguous value. Use the resulting response to wire up the review screen.

Evaluate DeepDoc only after baseline parsing measurements identify a failure it could solve. Keep general drawing interpretation as a stretch goal. The first demo can use visible drawing annotations and tables.
