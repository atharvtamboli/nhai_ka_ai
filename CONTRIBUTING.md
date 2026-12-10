# Contributing

## Get started

```sh
git clone https://github.com/atharvtamboli/nhai_ka_ai.git
cd nhai_ka_ai
git switch -c feat/dpr-width-check
```

Read the [first implementation pull request](ROADMAP.md#first-implementation-pull-request) and the [data contracts](ARCHITECTURE.md#proposed-contracts). This blueprint predates the application scaffold. The foundation pull request should pin toolchain versions and document the local install, run and test commands for the actual scaffold.

Start with a small fixture that has readable statements of the expected values, page references and comparison outcome. Keep synthetic and redistributable fixtures under `tests/fixtures/`. Put authorized private input files under `data/private/` for local runs and generated material under `artifacts/`.

## Working conventions

- Keep extractor output and rule decisions independently testable. When adding a rule, document its version, units, scope and intended behavior for missing or ambiguous input.
- Test a passing case, a discrepancy and an inconclusive case for each new check. Test page coordinates for both a normal page and a rotated page when changing evidence rendering.
- Include the validation commands and a short fixture-based walkthrough in implementation pull requests. Record the upstream version and attribution when bringing in third-party code.
- Keep restricted DPRs, drawings, standards, OCR dumps and report exports out of GitHub, including issues and pull requests. Use approved storage and processing for authorized samples. Use external model APIs only when the data owner has authorized that processing.
- Keep secrets in local environment variables or an ignored `.env` file. Use placeholder values in checked-in configuration templates.
