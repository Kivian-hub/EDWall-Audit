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

## CI and reproducibility

The GitHub workflow has `contents: read` only, uses pinned action revisions, and contains no publish, deploy, release-upload or Pages job. Its local equivalent is `python -B tools/ci_check.py`: it syntax-checks `src/tectum` without writing bytecode and runs the self-contained `tests/EW07` smoke tests. The clean-copy verification is stored outside Git under `.local/checks/` as release evidence.

The full working-copy test suite also uses local synthetic fixtures under `legacy/` and `.local/` that are intentionally excluded from the repository. It is therefore not claimed as a clone-only test run. Public CI runs only the self-contained smoke tests above until a distributable fixture policy exists.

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

Для локальной проверки: `python -B tools/ci_check.py` и `python -B tools/scan_secrets.py --tracked`. Полный набор тестов рабочей копии требует локальных синтетических фикстур `legacy/`/`.local/`, которые намеренно не входят в репозиторий; публичный CI проверяет только самодостаточные smoke-тесты. Server слушает только loopback с локальными SQLite-учётными записями; TLS/SSO/LAN нет. Подробности и ограничения — в [CHANGELOG.md](CHANGELOG.md). Лицензия — Apache-2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)).
