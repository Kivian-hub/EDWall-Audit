# EDWall Audit

EDWall Audit is the reconciliation module of EDWall. It validates reconciliation profiles, relates work rows to assignment rows, reports source contributions and totals, and provides local Portable and Server interfaces for synthetic engineering data.

> **Status:** local GitHub-preparation candidate `0.1.0-ew08-rc.3`, built from the accepted training-structural `0.1.0-ew06` Audit baseline. This is not a publication, not production acceptance and not a certified product. No remote is configured.

## Repository contents

- `src/tectum/audit/` — Audit Python package (profile validation and preview, contributions, reports, source/template registries, SQLite server/workspace and loopback web UI).
- `src/tectum/contracts/` — project-local training copy of the contract-validation helpers used by Audit.
- `src/portable/` — self-contained Audit Portable sources and build helper.
- `src/tests/` — the Audit test suite. Some tests use local fixtures that are deliberately not tracked (see below).
- `tests/EW07/` — self-contained candidate smoke tests used by the repository CI.
- `.github/workflows/ci.yml` — read-only CI for the candidate: no deployment or publishing jobs.
- Community files: `.github/ISSUE_TEMPLATE/`, `.github/pull_request_template.md`, `.github/CODEOWNERS` (placeholder team handle pending owner verification), [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md).
- `tools/ci_check.py`, `tools/scan_secrets.py` — local CI runner and high-confidence credential scanner.
- [CHANGELOG.md](CHANGELOG.md) — release notes, exact version and limitations.
- [LICENSE](LICENSE) (Apache-2.0) and [NOTICE](NOTICE).

## Run locally

Requirements for the Python package and tests: Python 3.12+; `pytest==9.1.1` for tests only. The Server uses the Python standard library. Portable needs no Python installation when the prebuilt HTML is supplied by the release process.

From the repository root:

    python -m pip install -r requirements-dev.txt   # only if pytest is not already installed
    python -B tools/ci_check.py
    python -B tools/scan_secrets.py --tracked

The self-contained smoke tests can also be run directly: `python -B -m pytest -q tests/EW07`.

To start the local loopback Server from the tracked source:

    cd src
    python -B -X utf8 -m tectum.audit.web --db ../audit.sqlite3 --project EW07-DEMO --scope demo account demoAuthor author
    python -B -X utf8 -m tectum.audit.web --db ../audit.sqlite3 --project EW07-DEMO --scope demo serve --port 8766

The account command prompts twice for a password (12–256 characters). Open `http://127.0.0.1:8766` in desktop Chrome or Edge. The Server binds loopback only; it is not an internet-facing service.

### Review and export E16 for Handover

Add the pinned `Contracts/src` directory to `PYTHONPATH` for the Audit Server and keep `Audit/src` available on the same path. Create separate `author` and `reviewer` accounts with the workspace scope. For explicitly synthetic inputs, start the server with `--training-e16` before `serve`.

1. Sign in as the author and open **E16 review and export**. Submit the matching E04 and E11 envelope JSON files. Each envelope holds the base64 manifest in `manifest` and the named base64 bytes in `files`.
2. Sign in as the reviewer. Open the revision, inspect the pinned standard and source, and use the original-file links to inspect evidence. Select the checked values and links to publish, enter the review reason, and choose **Approve and publish E16**. Use **Request changes** to close the review and request a new source revision.
3. Download the immutable E16 ZIP. It contains `manifest.json`, `files/data/payload.json` and `files/data/review.json`. Send it with the exact E04 and E11 parents to Handover. Repeated downloads return the archived bytes.

This workspace accepts complete E04 and E11 envelopes for one project and scope. E11 must reference the submitted E04. Each typed value or link observation must identify an original attachment by its exact SHA‑256 and a locator of the form `data/file.csv#row=2`. The register accepts up to 2,000 observations per revision. Disputed, duplicate and unchecked observations are ineligible for publication. A decision closes the revision and a correction requires a new one. The E16 publication contains the selected agreements. Handover evaluates completeness against the delivery profile separately.

## CI and reproducibility

The GitHub workflow has `contents: read` only, uses pinned action revisions, and contains no publish, deploy, release-upload or Pages job. Its local equivalent is `python -B tools/ci_check.py`: it syntax-checks `src/tectum` and runs the `tests/EW07` smoke tests and focused regression tests for approval, the Contracts bridge, and E02/E31 intake. The approval tests generate synthetic CSV inputs in a temporary directory. The clean-copy verification is stored outside Git under `.local/checks/` as release evidence.

The full working-copy test suite uses separately provisioned synthetic fixtures under `legacy/`, `verification/`, and `.local/`. Use `tools/ci_check.py` for the checks supported by a clean clone.

## Scope and known limitations

- Training-structural candidate only: no production acceptance, publication, deployment or legal review is implied by this repository.
- Synthetic data only. No working data, `.local` evidence, local paths or credentials are tracked. `legacy/`, `verification/`, `.local/` and internal planning files are ignored.
- Server is loopback only with local SQLite accounts; no TLS, SSO or LAN mode. Portable is a local file for desktop Chrome/Edge; no physical-phone or formal WCAG/NVDA/JAWS claim is made.
- Update/rollback evidence belongs to the EW-05 baseline and is recorded in the release evidence; there is no new in-place upgrade claim for this repository-preparation change.
- Full technical/candidate limitations are recorded in [CHANGELOG.md](CHANGELOG.md). Findings from later EW-07 hardening tasks live outside the tracked source when they are evidence rather than product code.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). This license choice was made for this Audit repository preparation; it does not change other EDWall projects.

---

## Кратко по-русски

EDWall Audit — модуль сверки: профили, ключи и источники, вклады и итоги, отчётность, Portable и локальный Server. Это **локальный кандидат подготовки к GitHub `0.1.0-ew08-rc.3`** на базе принятого training-structural `0.1.0-ew06`, не публикация и не продуктовая приёмка; remote не настроен.

Для локальной проверки: `python -B tools/ci_check.py` и `python -B tools/scan_secrets.py --tracked`. В чистом клоне CI запускает самодостаточные smoke-тесты и целевые регрессии. Полный набор рабочей копии требует отдельно подготовленных синтетических фикстур. Server слушает только loopback и использует локальные SQLite-учётные записи. Подробности и ограничения — в [CHANGELOG.md](CHANGELOG.md). Лицензия — Apache-2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)).
