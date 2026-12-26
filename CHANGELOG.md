# Changelog and release notes — EDWall Audit

## 0.1.0rc8 · 2026-12-27

Choose a worksheet beside each XLSX. The only sheet is selected automatically. For multiple assignment files, keep the saved profile and file order together. CSV has no worksheet selector. Download results, compare detail CSV or send to Handover after calculation. Select a row to inspect evidence. The profile, totals and exchange format remain unchanged.

## 0.1.0rc7 (2026-12-26)

- Select Atlas or EIMS independently of the system, light or dark theme. Use the same controls in Portable, jobs, extraction preview and E16. The English and Russian interfaces share these preferences.
- Jump to the contribution filter or job search with Ctrl+K or Command+K. Identify repeated profile runs by the job ID prefix. Printed registers keep their row identifiers.
- Pass explicit Atlas and EIMS choices to Handover, including changes made after launch. The Portable transfer supports both the rc6 and rc7 Suite directory names.
- Updated the README, screenshots and animated E16 review with synthetic data from the release candidate.

## 0.1.0rc6 (2026-12-26)

- Receive a bounded Tag Register workbook directly from 3D. Reconcile counts first and select actual costs without choosing the workbook again. Keep the Standard scope, input hashes and recipient evidence.
- Exchange repeated row comments with Handover Portable, confirm each message and save or merge a packet-specific history. Older peers retain the single-return protocol.
- The Server package retains Contracts 0.1.3 and its existing approval workflow.

## 0.1.0rc5 (2026-12-26)

- Send the current offline reconciliation with recipients to Handover Portable. Save a packet for manual transfer, verify receipts and return one row comment with a link to its evidence.
- Keep blocked results review-only and allow an optional local reviewer note on clean results. E16 remains a separate Server workflow.
- Stream large EDWall 3D Tag Register worksheets and preserve valid millisecond UTC timestamps in Portable. The original 32 MiB upload limit is unchanged.
- Server packaging now identifies 0.1.0rc5 and still uses EDWall Contracts 0.1.3. The Server runtime has no behavioral changes.

## 0.1.0rc4 (2026-12-26)

- Reject contradictory active object classes, empty checked values and missing or invalid original locators before reserving an E11 revision. Recheck selected rows in pending drafts before publishing E16. Previously issued archives retain their original bytes.
- Return complete access-denied responses for large bounded uploads on Windows.
- Open Server entry links with query parameters and carry the requested language and theme between pages.
- The Portable HTML is unchanged. The Server still requires edwall-contracts 0.1.3.

## Previous audit remediation (post `v0.1.0-ew08-rc.3`)

**Status:** private pre-release / training-structural candidate; not production-accepted or certified.

### Fixed

- Fixed invalid XML (`&` → `&amp;`) and corrected scope badge (`E02 · E04 · E10–E16`) in `docs/images/banner-light.svg` and `docs/images/banner-dark.svg`.
- Retook all 4 README screenshots from the live running Audit Server (no `jobs is not iterable` error, no `...` placeholders, translated Russian statuses/reason, unclipped buttons).
- Added `/favicon.ico` (`204 No Content`) route in `src/tectum/audit/web.py`.
- Guarded `response.json()` against non-JSON errors in `app.js` and `e16.js`, stripped UTF-8 BOM in `e16.js`, set `dataset.error = "true"` and `role="alert"` for errors, paused job polling when `document.hidden === true`, and added `Uint8Array` base64 fallback helpers for Chrome/Edge <140.

### Changed

- Split profile validation, typed keys, input tables, indexes, diagnostics and path tracing into focused modules. The existing public API and preview schema are retained.
- Rebuild current E02, conflict review, E16 and Portable workflows from versioned synthetic inputs. Historical authenticity checks remain separately runnable with original evidence. See [test inputs](TEST-INPUTS.md).
- Unified **Atlas Light** default with shared `localStorage` persistence (`auditTheme`, `auditLanguage`) and `?theme=&lang=` support across `/`, `/preview`, `/e16`, and **Audit Portable**.
- Added `:hover`, `:active`, `:disabled`, `[aria-pressed="true"]` styles, 24×24px checkboxes, `inline-flex` `.navlink`, `<nav aria-label>`, `<th scope="col">`, `<caption class="sr-only">`, explicit `type="button"`, accessible `<dialog>` confirmations, cross-links and `Sign out` on `/preview` and `/e16`, role guidance for `author`/`operator`, clickable delivery search results, humanized EN/RU error codes, empty states, loading text, and unified EN/RU terminology.
- Brought `src/portable/audit.html` and `src/portable/app.js` to parity with skip-link, labeled scroll regions, `flex-wrap` header, `prefers-reduced-motion`, full light A4 `@media print`, 1-column `.preview-summary` at `<=480px`, `rightSheet` hint, configurable `pageSize` (10/25/50), and tag/key filter.
- Updated `README.md` with private pre-release status (EN/RU), Key Advantages, 7-repo ecosystem table, honest parser/contract scope, full Audit Portable section, CLI/role docs, and accurate test/fuzz counts.
- Added `pyproject.toml`, expanded `.github/workflows/ci.yml` to a `windows-latest` + `ubuntu-latest` × Python `3.12` + `3.14` matrix, and added SVG XML validation to `tools/ci_check.py`.
- Updated `SECURITY.md` for private pre-release status. Kept `.github/dependabot.yml` at `open-pull-requests-limit: 0`.

## Previous commits since `v0.1.0-ew08-rc.3`

- `2a31462` — aligned `CODEOWNERS` test with `@Kivian-hub` and avoided secret-scan false positive in test fixture.
- `569204c` — added Atlas README, banners, E16 screenshots, GIF walkthrough, and checkbox CSS.
- `3f26abb` — added community files, `dependabot.yml`, `CODEOWNERS`, a11y/print CSS, and portable test URI.

## 0.1.0-ew08-rc.3 — local accessibility/community candidate — 2026-12-25

**Status:** candidate only; not product acceptance. Supersedes local rc.2 with small accessibility/community additions; no functional/data logic change beyond accessible names/roles.

### Added / fixed

- Server focusable scroll regions for Job register, Delivery register and preview result now have `role="region"` with `aria-labelledby` pointing at their headings (localized text). Fixes an unnamed focusable generic region found by the EW-08 ARIA audit; regression checked.
- Community preparation: issue forms (bug/feature), pull-request template, `CONTRIBUTING.md`, `SECURITY.md`, and `CODEOWNERS` (later updated to `@Kivian-hub` in `2a31462`).

## 0.1.0-ew07-rc.2 — local GitHub-preparation candidate — 2026-12-25

**Status:** candidate only; not product acceptance. Supersedes local rc.1 with a Python 3.12/Linux compatibility fix.

### Fixed

- Audit Server now starts on Python 3.12/Linux/WSL: added a local no-dependency fallback for Windows reserved upload leaf names matching Python 3.13+ semantics (`ntpath.isreserved` remains used on Python 3.13+).
- Added a self-contained regression test for reserved upload names.

### Re-verification (EW-07)

- Windows Python 3.14 and WSLg Ubuntu 24.04 / Python 3.12.3 smoke checks passed.

## 0.1.0-ew07-rc.1 — local GitHub-preparation candidate — 2026-12-25

**Status:** candidate only; not product acceptance. Adds repository governance and CI preparation on top of the `0.1.0-ew06` Audit baseline.

### Added

- Apache-2.0 `LICENSE` and `NOTICE`, `.gitignore`, `.gitattributes`, read-only `.github/workflows/ci.yml`, `requirements-dev.txt`, `tools/ci_check.py`, `tools/scan_secrets.py`, and self-contained `tests/EW07/` smoke tests.

### Known limitations and non-claims

- Private pre-release / training-structural candidate; no production acceptance or formal certification is claimed.
- Server is loopback-only with local SQLite accounts (no TLS, SSO, or LAN).
- Clean-clone CI (`tools/ci_check.py`) runs 40 self-contained tests across `tests/EW07` and `src/tests/AU5/{test_security_regressions,test_contracts_bridge,test_e02_e31_intake}.py`; the full 282-test suite requires untracked local workspace fixtures in `legacy/` and `.local/`.

## Baseline — 0.1.0-ew06 (accepted training-structural Audit candidate)

Accepted canonical release archive `Audit-0.1.0-ew06.zip` sha256 `35f54bb4e1cfcdfa8872f382c6e66ac4c7ce5988ebd62b27839b195e2097a526`; canonical `RELEASE-RECORD.json` sha256 `709896b8302634cc15b24cace210c919db456825e3728dccb226a59683bfab51`; Portable HTML sha256 `5fafffdea3b378f13a409236962edb6b18a0815c97c4b27df4fe0269ec1cbc2d`. These artifacts and their evidence remain outside the tracked repository and are not republished here.
