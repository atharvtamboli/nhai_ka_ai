# Contributing

## Get started

```sh
git clone https://github.com/atharvtamboli/nhai_ka_ai.git
cd nhai_ka_ai
git switch -c feat/dpr-width-check
```

Read the [data contracts](ARCHITECTURE.md#proposed-contracts) and [run the local width audit](README.md#run-the-width-audit-locally). The first milestone uses the pinned Python 3.11 setup described there.

## Test the width audit

Run the following with the virtual environment active:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The tests cover mismatching, matching, missing and ambiguous measurements, the exact highlight regions, and the persisted review history. To regenerate both synthetic PDFs, run `python scripts/make_fixtures.py`. The PDF generator contains the source values and the expected discrepancy.

Package tests cover all 15 rules against matching and mismatching fixtures, saved reviews, clause versioning, and adapter contracts. To run the PDF integration tests, install `requirements-extraction.txt` alongside the test requirements and set `DPR_TEST_DOCLING=1` before running pytest. Docling needs its model artifacts. The Ollama and RAGFlow tests simulate the service responses locally.

Upload, export, account and reader tests build their PDFs in memory with `tests/pdfs.py`. They cover the upload-to-audit flow with and without Docling, the reviewer's include step, PDF and Excel exports, each role's limits, the text-layer table reader, and drawing annotations. `create_app()` leaves sign-in off unless you pass `require_login=True`, so existing tests run without accounts. A new route that changes data must be added to `POLICY` in `app/auth.py`. Until then it needs the `admin` role, and `tests/test_auth.py` fails.

Start with a small fixture that has readable statements of the expected values, page references and comparison outcome. Keep synthetic and redistributable fixtures under `tests/fixtures/`. Put authorized private input files under `data/private/` for local runs and generated material under `artifacts/`.

## Working conventions

- Keep extractor output and rule decisions independently testable. When adding a rule, document its version, units, scope and intended behavior for missing or ambiguous input.
- Test a passing case, a discrepancy and an inconclusive case for each new check. Test page coordinates for both a normal page and a rotated page when changing evidence rendering.
- Include the validation commands and a short fixture-based walkthrough in implementation pull requests. Record the upstream version and attribution when bringing in third-party code.
- Keep restricted DPRs, drawings, standards, OCR dumps and report exports out of GitHub, including issues and pull requests. Use approved storage and processing for authorized samples. Use external model APIs only when the data owner has authorized that processing.
- Keep secrets in local environment variables or an ignored `.env` file. Use placeholder values in checked-in configuration templates.
