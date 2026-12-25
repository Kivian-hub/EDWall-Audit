<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="EDWall · Audit — Document extraction, revision ledger, quality rules and reviewed E16 releases" src="docs/images/banner-light.svg" width="100%">
</picture>

<p><strong>Trace every engineering value back to its exact source cell, revision and review decision.</strong></p>

<p>
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#walkthrough">Walkthrough</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#russian">Русский</a>
</p>

<p>
  <a href="https://github.com/Kivian-hub/EDWall-Audit/actions/workflows/ci.yml"><img alt="Audit CI" src="https://github.com/Kivian-hub/EDWall-Audit/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache-2.0 License" src="https://img.shields.io/badge/license-Apache--2.0-124f43"></a>
  <img alt="Python stdlib" src="https://img.shields.io/badge/runtime-Python%203.12%2B%20stdlib-3776ab">
  <img alt="Tests" src="https://img.shields.io/badge/pytest-282%20passed-126953">
</p>

</div>

**EDWall Audit** collects source deliveries (CSV, XLSX, PDF, DOCX, JSON, XML), tracks every revision without overwriting history, reconciles contributions across joins, validates rules from **EDWall Standard**, manages review issues, and exports immutable **E16** approval packages for **Handover** (and **E11–E13** packages for **3D**).

---

## Walkthrough

![EDWall Audit walkthrough: jobs login, dark Atlas theme, E16 review register, observation selection and Russian locale](docs/images/demo-walkthrough.gif)

---

## Screenshots

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/audit-e16-light.png" alt="EDWall Audit E16 review and export workspace in light Atlas theme" width="100%">
      <br><sub><b>E16 Review &amp; Export (Light Atlas)</b> — pinned E04/E11 hashes &amp; selective approval</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/audit-e16-ru.png" alt="EDWall Audit E16 review workspace in Russian" width="100%">
      <br><sub><b>Согласование E16 (RU)</b> — bilingual UI with dynamic ARIA labels</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/audit-jobs-light.png" alt="EDWall Audit Server light Atlas theme" width="100%">
      <br><sub><b>Audit Server (Light Atlas)</b> — loopback-only SQLite workbench</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/audit-jobs-dark.png" alt="EDWall Audit Server dark Atlas theme" width="100%">
      <br><sub><b>Audit Server (Dark Atlas)</b> — full theme &amp; keyboard parity</sub>
    </td>
  </tr>
</table>

---

## Architecture

```mermaid
flowchart LR
    SRC["Sources\nCSV · XLSX · PDF · DOCX · XML · JSON"] --> IN["Intake & Extraction\nRevision Ledger"]
    ST["Standard\nE04 Profile"] --> CHK["Reconciliation &\nQuality Rules"]
    IN --> CHK
    CHK --> REV["Reviewer\nE16 Approval"]
    REV -->|"E11–E13"| D3["EDWall 3D"]
    REV -->|"immutable E16 ZIP"| HO["EDWall Handover"]
```

---

## Key Features

- **Immutable source provenance** — exact SHA-256 hashes, file/sheet/row/page locators, and non-destructive revision history (`full` / `delta`).
- **Contribution reconciliation (`A01 / A02`)** — detects duplicate keys, double counting, orphans, mixed alphabets, leading-zero loss, and unassigned values across joins.
- **Selective E16 review & export** — separate `author` and `reviewer` accounts; disputed or unchecked observations are excluded before sealing an immutable E16 ZIP.
- **Safe web UI** — **0 `.innerHTML =` calls**, strict HTTP `Content-Security-Policy`, Atlas light/dark themes, EN/RU toggle, skip-links, `prefers-reduced-motion`, and light `@media print`.
- **Bounded & hardened** — XLSX bomb protection, 900+ parser fuzz iterations without crashes, loopback-only Server binding.

---

## Quickstart

**Requirements:** Python 3.12+ (runtime uses stdlib only; `pytest==9.1.1` for tests).

```powershell
# Run CI check, secret scan, and full test suite
python -B tools/ci_check.py
python -B tools/scan_secrets.py --tracked
python -B -m pytest -q

# Start local loopback Audit Server
cd src
python -B -X utf8 -m tectum.audit.web --db ../audit.sqlite3 --project DEMO --scope demo account demoAuthor author
python -B -X utf8 -m tectum.audit.web --db ../audit.sqlite3 --project DEMO --scope demo serve --port 8766
```

Open `http://127.0.0.1:8766` in Chrome or Edge.

### Review & export E16 for Handover

1. Add `Contracts/src` to `PYTHONPATH` alongside `Audit/src`, create separate `author` and `reviewer` accounts, and pass `--training-e16` for synthetic inputs.
2. Sign in as `author`, open **E16 review and export**, and submit matching **E04** and **E11** envelope JSON files.
3. Sign in as `reviewer`, inspect pinned hashes and original-file links, select checked observations, enter a reason, and click **Approve and publish E16** (or **Request changes**).
4. Download the immutable E16 ZIP (`manifest.json`, `files/data/payload.json`, `files/data/review.json`) and transfer it to **Handover** with its exact E04/E11 parents.

---

## Repository Layout

- `src/tectum/audit/` — Python package (profiles, reconciliation, reports, templates, E02/E16/E31 intake, loopback web server & Atlas assets)
- `src/portable/` — self-contained Audit Portable sources and builder
- `src/tests/` & `tests/EW07/` — full suite (`282 passed`) + clean-CI smoke tests
- `tools/` — `ci_check.py`, `scan_secrets.py`
- `.github/` — SHA-pinned read-only CI (`ci.yml`), `dependabot.yml`, `CODEOWNERS`, issue/PR templates
- [`CHANGELOG.md`](CHANGELOG.md) · [`SECURITY.md`](SECURITY.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · [`SUPPORT.md`](SUPPORT.md) · [`LICENSE`](LICENSE) · [`NOTICE`](NOTICE)

---

<a id="russian"></a>

## Русский

**EDWall · Audit** — модуль сбора, сверки, контроля качества и согласования инженерных данных СУИД **EDWall**. Сохраняет оригиналы и все ревизии, раскрывает вклад каждой строки при объединении, проверяет правила **Standard** и выпускает неизменяемые пакеты **E16** для **Handover** и **E11–E13** для **3D**.

- **Безопасный UI:** 0 вызовов `.innerHTML =`, HTTP-заголовок CSP, светлая/тёмная темы «Атлас», EN/RU, skip-link, `prefers-reduced-motion` и печатный лист (`@media print`).
- **Проверка:** `python -B tools/ci_check.py`, `python -B tools/scan_secrets.py --tracked`, `python -B -m pytest -q` (`282 passed`).
- **Ограничения:** Server слушает только loopback (`127.0.0.1`), локальные учётные записи SQLite (без TLS/SSO). Синтетические данные.
- **Лицензия:** [Apache License 2.0](LICENSE) · [NOTICE](NOTICE) · [SECURITY.md](SECURITY.md).
