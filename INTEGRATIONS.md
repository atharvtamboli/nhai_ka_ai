# Upstream integrations

The plan uses a Complyra-derived foundation with project-owned schemas, engineering rules and evidence checks. Each adapter should emit the contracts in [Architecture](ARCHITECTURE.md) so the application can swap providers independently.

| Upstream | Priority | Integration plan | Published license |
| --- | --- | --- | --- |
| [Complyra](https://github.com/weiguangli-io/complyra) | P0 | Inspect a pinned revision in a separate branch or checkout, then adopt a fork or selective import as the FastAPI, React and LangGraph foundation. Verify role permissions, the approval pause and audit events before wiring in DPR processing. | MIT |
| [Docling](https://github.com/docling-project/docling) | P0 | Pin as a Python dependency and use as the primary local PDF/OCR and table parser. Map page provenance into our evidence records. Test text PDFs and scanned tables. | MIT for code. Review model terms separately. |
| [LangExtract](https://github.com/google/langextract) | P0 | Pin as a Python dependency for schema-guided extraction. Translate grounded text offsets through Docling blocks to page evidence and validate output with Pydantic. Check local model support against the fixture. | Apache-2.0 |
| [BIM-Lawyer](https://github.com/MayconAlvesss/BIM-Lawyer) | P0 | Use its strategy-based rule architecture as a reference for project-owned highway rules. Validate the rule contract on a synthetic width mismatch before considering any code reuse. | MIT |
| [Regulations-Tracking-RAG-System](https://github.com/pkprajapati7402/Regulations-Tracking-RAG-System) | P1 | Use its RBI-focused retrieval, supersession handling and citation evaluation as references. Build a highway clause index from authorized sources and test with current and superseded versions. | README states MIT. Confirm the license grant and notices for the pinned files before copying. |
| [RAGFlow](https://github.com/infiniflow/ragflow) | P1 | Evaluate DeepDoc as an isolated fallback for difficult scans and complex tables. Compare the recovered cells, box alignment and runtime to Docling on the same pages before adopting it. | Apache-2.0 for the repo. Review bundled model and component terms separately. |

For Phase 0, record the candidate version or commit, license and notices, transitive dependencies, model terms and smoke-test result for each adopted component. Preserve attribution upstream requires. Keep code adoption separate from access to engineering standards and sample corpora, which have their own usage terms.
