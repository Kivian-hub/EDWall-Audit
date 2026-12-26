<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="EDWall · Audit — Document extraction, revision ledger, quality rules and reviewed E16 releases" src="docs/images/banner-light.svg" width="100%">
</picture>

<p><strong>Trace every engineering value back to its exact source cell, revision and review decision.</strong></p>

<p>
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#audit-portable">Portable</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#edwall-ecosystem">Ecosystem</a> ·
  <a href="#parser-and-contract-scope">Scope</a> ·
  <a href="#russian">Русский</a>
</p>

<p>
  <a href="https://github.com/Kivian-hub/EDWall-Audit/actions/workflows/ci.yml"><img alt="Audit CI" src="https://github.com/Kivian-hub/EDWall-Audit/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache-2.0 License" src="https://img.shields.io/badge/license-Apache--2.0-124f43"></a>
  <img alt="Python stdlib" src="https://img.shields.io/badge/runtime-Python%203.12%2B%20stdlib-3776ab">
  <img alt="Status" src="https://img.shields.io/badge/status-private%20pre--release-a14021">
</p>

</div>

> **Status: Private pre-release / training-structural candidate.** Not production-ready and not certified. Audit Server binds strictly to loopback (`127.0.0.1`) with local SQLite accounts (no TLS, SSO, or LAN support) and operates on synthetic training data.

**EDWall · Audit** collects source deliveries (CSV, XLSX, PDF, DOCX, JSON, XML), records every revision without overwriting history, reconciles contributions across joins (`A01 / A02`), validates rules from **EDWall Standard**, manages review issues, and exports immutable **E16** approval packages (plus local **E11–E13** draft projections).

---

Portable checks require the source and assignment files. Historical acceptance checks also require their original external evidence. See [test groups](TEST-INPUTS.md).

## 0.1.0rc8 · Working with this update

Choose a worksheet beside each XLSX. The only sheet is selected automatically. For multiple assignment files, keep the saved profile and file order together. CSV has no worksheet selector. Download results, compare detail CSV or send to Handover after calculation. Select a row to inspect evidence. The profile, totals and exchange format remain unchanged.

## Quickstart

[Audit 0.1.0rc8 downloads](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v0.1.0-rc.8) · [Suite with the other modules](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v0.3.5)

- For local files, extract **EDWall-Audit-Portable-0.1.0rc8.zip** and open **Audit-Portable.html** with Chrome or Edge. Keep the Suite directories together for direct transfers.
- For accounts, job history and E16 decisions, extract **EDWall-Audit-Server-0.1.0rc8.zip**. Follow the enclosed offline installation steps for the two wheels.

### Choose your workspace

Use **Interface** in the header at any time. **Atlas** starts with a document layout and horizontal navigation. **EIMS** uses compact panels and a persistent left navigator on wide screens. On small screens, controls wrap and tables scroll inside their panels. Switching layouts keeps the current selection and inputs.

Choose **Theme** independently. **System** follows changes to the operating system. **Light** and **Dark** override it. Switch English and Russian separately. Audit remembers these choices when browser storage is available. A launch link such as `?ui=eims&theme=dark&lang=ru` takes precedence. The interface values are `atlas` and `eims`. The theme values are `auto`, `light` and `dark`.

Press **Ctrl+K** or **Command+K** to focus the contribution filter in Portable or the signed-in job search in Server. The filter affects the display only. Direct handoff to Handover includes the full reconciliation.

### Development checks

**Requirements:** Python 3.12+, `pytest==9.1.1` for tests and Node.js 20+ for CI. Wheel installations require `edwall-contracts==0.1.3` from the authorized distribution. See [offline installation and test suites](TEST-INPUTS.md).

```powershell
# Self-contained clean-clone checks, including Portable UTC boundaries
python -B tools/ci_check.py
python -B tools/scan_secrets.py --tracked

# Complete current suite after installing the Contracts wheel and browser tools
# described in TEST-INPUTS.md. Use "msedge" if Chrome is unavailable.
$env:EDWALL_BROWSER = "chrome"
python -B tools/verify.py all --junitxml .local/current.xml

# Only for custodians of the original historical evidence
python -B tools/verify.py historical --junitxml .local/archive.xml
```

### Start Audit Server (loopback only)

Passwords must be **12–256 characters** (prompted interactively via `getpass`).

```powershell
cd src
python -B -X utf8 -m tectum.audit.web --db ../audit.sqlite3 --project DEMO --scope demo account demoAuthor author
python -B -X utf8 -m tectum.audit.web --db ../audit.sqlite3 --project DEMO --scope demo account demoReviewer reviewer
python -B -X utf8 -m tectum.audit.web --db ../audit.sqlite3 --project DEMO --scope demo serve --port 8766
```

Open `http://127.0.0.1:8766` in Chrome or Edge.

### CLI Entrypoints & Server Roles

| Entrypoint | Purpose |
|---|---|
| `python -B -m tectum.audit.web` | Loopback multi-role HTTP server, account CLI (`account`, `remove-account`, `serve`) |
| `python -B -m tectum.audit.server` | Headless SQLite job queue, profile registry, and worker CLI |
| `python -B -m tectum.audit.template_cli` | Local versioned extraction template inspection & execution |
| `python -B src/portable/build.py <output.html>` | Bundle standalone **Audit Portable** HTML (output must stay inside `Audit/`) |

| Role | Capabilities |
|---|---|
| `author` | Register profiles, queue/start/cancel/recover own jobs, upload templates on `/preview`, submit E04+E11 packages on `/e16` |
| `reviewer` | Review completed reconciliation jobs, approve/publish or request changes on `/e16` (cannot self-review) |
| `reader` | Read jobs, search reports, inspect source deliveries, run extraction previews on `/preview`, view E16 packages |
| `operator` | Register source deliveries via configured adapters (`--source-root`, `--source-sqlite`), inspect deliveries, run extraction previews on `/preview` |

### Review & Export E16 for Handover

1. Install the pinned Contracts wheel. For addressed E04, set the recipient's `--scope` and `--e04-manifest-sha256` **before** the `serve` command using an independently approved manifest digest. A configured digest also applies to legacy E04. E04 0.1.0 remains available without the pin.
2. Create separate `author` and `reviewer` accounts and pass `--training-e16` when testing synthetic inputs.
3. Sign in as `author`, open **E16 review and export** (`/e16`), and upload matching **E04** and **E11** envelope JSON files.
4. Sign in as `reviewer`, inspect pinned SHA-256 hashes and original-file links, select checked observations, enter a reason, and click **Approve and publish E16** (or **Request changes**).
5. Download the immutable E16 ZIP (`manifest.json`, `files/data/payload.json`, `files/data/review.json`) for **EDWall Handover**.

---

## Key Advantages — Why EDWall Audit?

- **Deterministic `A01 / A02` lineage** — every value keeps exact SHA-256 hashes and file/sheet/row/cell/page/XPath locators across `full` and `delta` revisions; detects duplicate keys, double counting, orphans, mixed alphabets, leading-zero loss, and unassigned values.
- **Zero-install offline Portable + loopback Server** — run a single self-contained HTML file (`Audit Portable`) directly in Chrome/Edge with no server, or run the multi-role SQLite **Audit Server** locally on `127.0.0.1`.
- **Immutable revisions & separation of duties** — source deliveries, templates, jobs, and E16 approvals are append-only; authors cannot approve their own E16 releases, and disputed/unchecked observations are excluded before sealing.
- **Hardened stdlib runtime** — Python 3.12+ with the EDWall Contracts package, **0 `.innerHTML` calls**, strict HTTP `Content-Security-Policy`, XLSX decompression-bomb bounds, and **720 default mutation fuzz iterations** across CSV, JSON, and XLSX (`verification/ew07_audit_fuzz.py`, `verification/ew08_audit_fuzz.py`, 120 × 3 each).
- **Two bilingual interfaces** with labelled controls, keyboard shortcuts, visible focus, reduced motion and light print views for both color schemes.

---

## Walkthrough

The reviewer selects a checked observation in Atlas and switches to EIMS. The selection survives theme and language changes. The final frames show the confirmation and release of a synthetic E16 case.

<details>
<summary>Play the eight-step review (animated GIF)</summary>

![Audit Server E16 review in Atlas and EIMS with English and Russian controls](docs/images/demo-walkthrough.gif)

</details>

---

## Screenshots

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/audit-jobs-light.png" alt="EDWall Audit Server job register and details in Atlas Light theme" width="100%">
      <br><sub><b>Audit Server (Atlas Light)</b> — populated job register, totals &amp; report artifacts</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/audit-jobs-dark.png" alt="EDWall Audit Server job register and details in EIMS Dark" width="100%">
      <br><sub><b>Audit Server (EIMS Dark)</b> — navigation, search and job history</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/audit-e16-light.png" alt="EDWall Audit E16 review and export workspace in Atlas Light theme" width="100%">
      <br><sub><b>E16 in Atlas Light (EN)</b> — pinned E04/E11 hashes &amp; selective approval</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/audit-e16-ru.png" alt="EDWall Audit E16 review and export workspace in Russian" width="100%">
      <br><sub><b>E16 в EIMS Dark (RU)</b> — translated statuses, reason &amp; unclipped actions</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/audit-portable-atlas.png" alt="Atlas Dark with source and assignment files loaded in Portable" width="100%">
      <br><sub><b>Portable (Atlas Dark)</b> — reconcile local CSV files</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/audit-portable-eims.png" alt="EIMS Light with a completed reconciliation in Portable" width="100%">
      <br><sub><b>Portable (EIMS Light)</b> — the same calculation and handoff controls</sub>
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
    REV -->|"E11–E13 (local draft)"| D3["EDWall 3D"]
    REV -->|"immutable E16 ZIP"| HO["EDWall Handover"]
```

---

## EDWall Ecosystem

[Repository map and cross-module responsibilities](https://github.com/Kivian-hub/EDWall-System#edwall-ecosystem) · Access requires membership while private.

## Audit Portable

Build a single-file, zero-install offline HTML workbench with embedded Atlas and EIMS styles, policy, and scripts (`connect-src 'none'`):

```powershell
python -B src/portable/build.py .local/dist/Audit-Portable.html
```

**Included offline:** CSV/XLSX reconciliation with profile save/restore, configurable pagination (10/25/50) and tag/key filter, detail CSV comparison, source delivery intake with cell evidence, project copy save/restore, and JSON-pointer extraction preview.

### Send a reconciliation to Handover Portable

1. Use verified release files. Keep the suite directory layout intact, or place a compatible **Handover.html** beside **Audit-Portable.html** in the same local folder. Open Audit in a current desktop Chrome or Edge browser.
2. Choose the source and assignment tables, check the scope and UTC timestamp, then select **Calculate**. The packet includes every row in source order, even with a filter active. It contains recipients, locators, totals and input names and hashes. It excludes the original documents.
3. Unresolved assignments, nonzero split rounding remainders, calculation blockers or failed detail comparisons restrict the result to review. For a clean result you may add your own reviewer name and reason. This local note provides no identity verification.
4. Select **Send to Handover**. Allow the local window to open. Audit checks the receipt against the packet hash and row count. Keep both windows open. With Handover 0.6.3 or later, select a row in either register, enter a comment and send it. Repeat for any row. Click a row ID in the discussion to inspect evidence. Save the receipt and discussion before changing inputs or leaving the page. Neither alters source data or grants customer approval.
5. For a manual transfer select **Save packet**, then **Open Audit packet** in Handover. Download a receipt or comment there and open it in the matching Audit panel. Keep the saved files private. A missing receipt means delivery is unconfirmed. Check the receiver before trying again.

The compact UTF-8 format `edwall.audit.review.v1` supports 1–100,000 rows and a maximum file size of 128 MiB. Amounts stay decimal strings. The checksum covers the exact UTF-8 encoding of `JSON.stringify(payload)`. The sender checks the opened file window and a random nonce before using the private message port. Local files must be trusted independently. Checksums detect data changes and do not authenticate either user. E16 approval and customer delivery remain separate Server operations.

### Keep a discussion with this packet

Each comment accepts 1–1,000 characters after trimming. Each send has its own ID and receipt, including repeated text on the same row. The list displays 20 messages per page, newest first. There is no message-count limit. Save the packet and **Save history** before leaving or changing the calculation. For manual exchanges use **Add locally** for each message and **Open history** to merge the compact JSON for the identical packet. A recalculation must preserve the scope, timestamp, input bytes and review choices to reproduce the same digest. Reopening an existing packet in Handover is usually easier. Keep each file within 128 MiB. Exported histories are unsigned, contain sensitive text and carry no proof of receipt.

The v2 discussion uses per-direction sequence numbers and a logical clock, with the random message ID resolving simultaneous edits. Duplicate frames are acknowledged again, conflicting IDs and stale live messages are rejected. Imports validate every row and merge by ID atomically. Earlier receivers can return a single v1 comment. Identical v1 files have no separate IDs and are treated as a repeat.

### Receive a model from EDWall 3D

Use the verified suite layout or put Audit-Portable.html beside EDWall-3D.html. Send the current register from 3D. Allow the local tab to open. Audit checks the workbook SHA-256, sheet structure, row count and unique Tag values, then creates a count CSV, a hash-bound profile and a reconciliation. A receipt confirms completion even if some rows require review. The scope shows Standard project/revision when supplied, otherwise 3D and the workbook digest. Keep Model.xlsx and the generated count CSV with the saved profile to reproduce the result.

One unit per tag represents a count only. Empty GlobalId values remain unassigned. A comma-separated geometry list stays intact and is flagged as ambiguous. **Reconcile actual costs (CSV)** accepts a UTF-8 file with work_id, cost and currency columns, one work per key. Match work_id to Tag exactly, including case and leading zeros. The complete model remains selected. Unmatched costs require review. Model-only tags appear in the detail CSV as unused rows. An invalid file leaves the previous calculation in place.

### Large 3D tag registers

Choose the matching profile with the 3D workbook in the specified input order. For a **Tag Register** worksheet from EDWall 3D with the eleven standard columns from Tag through 3D, the Portable reader accepts up to 100,000 data rows of inline text. Worksheets above 32 MiB use a dedicated streaming reader capped at 128 MiB expanded. It rejects formulas, unsupported markup, non-contiguous cells and invalid references. The workbook file and other XML members retain their 32 MiB limits. A generic large Excel workbook, formatted report or formula workbook may require a values-only export in a supported layout.

| Capability | Audit Portable | Audit Server |
|---|---|---|
| Install / backend | Single local HTML file | Python 3.12+ stdlib + SQLite |
| Network / binding | None (`connect-src 'none'`) | Loopback `127.0.0.1` only |
| Roles & separation of duties | Single local user | `author`, `reviewer`, `reader`, `operator` |
| Source deliveries | Local folder + project JSON copy | Server-side adapters (`--source-root`, `--source-sqlite`) |
| Extraction preview | JSON Pointer templates | JSON Pointer, XLSX, PDF, DOCX, XML, Regex |
| E16 review & ZIP export | Not included | Full web/API (requires `EDWall-Contracts`) |
| Atlas and EIMS, system/light/dark theme, EN/RU, print | Yes | Yes |

---

## Parser and Contract Scope

### Implemented Parser Subsets (honest limits)

- **PDF** (`pdf_templates.py`): PDF 1.4, one direct stream per page, optional ASCII85 and Flate, single-byte ToUnicode bfchar maps and positioned Tm/Tj text. Limits are 8 MiB decoded per page and 32 MiB in total. Scans need manual review. No OCR.
- **DOCX** (`docx_templates.py`): direct body `<w:p>` and `<w:tbl>` elements, 1 non-empty paragraph per cell.
- **XLSX** (`xlsx_templates.py`, `tabular.py`): values-only cell extraction, `xlsx-two-row` merged-group + leaf header templates, bounded decompression.
- **XML** (`xml_templates.py`): single namespace, no DTD / external entities, UTF-8 only.
- **JSON** (`templates.py`): JSON Pointer field provenance with immutable versioned templates.
- **Regex** (`regex_templates.py`): named capture groups with character offsets and 5 s subprocess timeout.
- **SQLite** (`source_adapters.py`): read-only snapshot adapter.

### Contract Coverage

| Contracts | Status in EDWall Audit |
|---|---|
| `E04 + E11 → E16` | Full web/API review & immutable ZIP export (requires external `EDWall-Contracts` on `PYTHONPATH`) |
| `E02`, `E10`, `E14`, `E15`, `E18`, `E31` | Library-only modules (`e02_intake.py`, `inbound_register.py`, `return_intake.py`, `e31_intake.py`) |
| `E11–E13` | Local draft projections (`projection.py`) |
| `E05–E08`, `E22`, `E26` | Not implemented |

---

## Repository Layout

- `src/tectum/audit/` — Python package (profiles, reconciliation, reports, templates, E02/E16/E31 intake, loopback web server and shared appearance controls)
- `src/portable/` — self-contained Audit Portable sources and builder
- `src/tests/` & `tests/` — [standalone, integration and historical test suites](TEST-INPUTS.md)
- `tools/` — `ci_check.py` (compile + SVG XML check + self-contained pytest), `scan_secrets.py`
- `.github/` — SHA-pinned read-only CI matrix (`windows-latest` & `ubuntu-latest`, Python `3.12` & `3.14`), `dependabot.yml` (`open-pull-requests-limit: 0`), `CODEOWNERS`, issue/PR templates
- [`CHANGELOG.md`](CHANGELOG.md) · [`SECURITY.md`](SECURITY.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · [`SUPPORT.md`](SUPPORT.md) · [`LICENSE`](LICENSE) · [`NOTICE`](NOTICE)

---

<a id="russian"></a>

## Русский

> **Статус: закрытый предрелиз / учебно-структурный кандидат.** Не предназначен для промышленной эксплуатации и не сертифицирован. Server слушает только loopback (`127.0.0.1`), использует локальные учётные записи SQLite (без TLS/SSO/LAN) и синтетические данные.

**EDWall · Audit** — модуль сбора, сверки, контроля качества и согласования инженерных данных СУИД **EDWall**. Сохраняет оригиналы и все ревизии без перезаписи истории, раскрывает вклад каждой строки при объединении (`A01 / A02`), проверяет правила **Standard** и выпускает неизменяемые пакеты **E16** (требуется внешний `EDWall-Contracts`).

- **Преимущества:** детерминированная трассируемость до ячейки/страницы, офлайн **Audit Portable** + локальный **Audit Server**, неизменяемые ревизии, 0 вызовов `.innerHTML`, строгий CSP, stdlib Python 3.12+, интерфейсы Atlas и EIMS с системной, светлой или тёмной темой, EN/RU, печатный лист A4.
- **Экосистема (все 7 репозиториев сейчас закрыты):** [`System`](https://github.com/Kivian-hub/EDWall-System) · [`Standard`](https://github.com/Kivian-hub/EDWall-Standard) · [`Audit`](https://github.com/Kivian-hub/EDWall-Audit) · [`3D`](https://github.com/Kivian-hub/EDWall-3D) · [`Handover`](https://github.com/Kivian-hub/EDWall-Handover) · [`Hub`](https://github.com/Kivian-hub/EDWall-Hub) · [`Contracts`](https://github.com/Kivian-hub/EDWall-Contracts).
- **Ограничения парсеров и контрактов:** PDF 1.4 (ASCII85, Flate, однобайтовые таблицы ToUnicode bfchar, Tm/Tj, без OCR), DOCX (прямые `<w:p>/<w:tbl>`, 1 непустой абзац/ячейка), XLSX (только значения, `xlsx-two-row`), XML (одно пространство имён, без DTD), JSON Pointer, Regex (таймаут 5 с), SQLite (read-only). Контракты: `E04+E11→E16` (web/API), `E02/E10/E14/E15/E18/E31` (библиотека), `E11–E13` (локальные черновые проекции), `E05–E08/E22/E26` не реализованы.
- **Проверка:** `python -B tools/ci_check.py` (автономные тесты, UTC, компиляция, SVG XML), `python -B tools/scan_secrets.py --tracked`, полный прогон `python -B tools/verify.py all` требует Contracts 0.1.3, Node.js, Playwright и браузер Chromium. Подлинность архивных материалов проверяется отдельно командой `python -B tools/verify.py historical`. Для адресного E04 задайте `--scope` и независимый `--e04-manifest-sha256` при запуске сервера.
- **Выбор вида.** В шапке выберите «Интерфейс» и «Тема». В Atlas разделы расположены сверху. В EIMS на широком экране разделы доступны слева. Клавиши Ctrl+K открывают фильтр по тегу в Portable или поиск по заданиям в Server. При смене вида сохраняются выбранные строки и введённые данные.
- **Сборка Portable:** `python -B src/portable/build.py .local/dist/Audit-Portable.html`.
- **Лицензия:** [Apache License 2.0](LICENSE) · [NOTICE](NOTICE) · [SECURITY.md](SECURITY.md).
