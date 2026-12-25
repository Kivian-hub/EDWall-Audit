# Changelog and release notes — EDWall Audit

## 0.1.0-ew08-rc.3 — local accessibility/community candidate — 2026-12-25

**Status:** candidate only; not published, not product acceptance. Supersedes local rc.2 with small accessibility/community additions; no functional/data logic change beyond accessible names/roles.

### Added / fixed

- Server focusable scroll regions for Job register, Delivery register and preview result now have `role="region"` with `aria-labelledby` pointing at their headings (localized text). Fixes an unnamed focusable generic region found by the EW-08 ARIA audit; regression checked.
- Community preparation: issue forms (bug/feature), pull-request template, CONTRIBUTING.md, SECURITY.md, and CODEOWNERS. The `@edwall/audit-maintainers` team handle is explicitly marked as an unverified placeholder because no GitHub network verification is allowed; it must be replaced before publication.

## 0.1.0-ew07-rc.2 — local GitHub-preparation candidate — 2026-12-25

**Status:** candidate only; not published, not product acceptance. Supersedes local rc.1 with a Python 3.12/Linux compatibility fix. No other functional change is claimed.

### Fixed

- Audit Server now starts on Python 3.12/Linux/WSL: `ntpath.isreserved` is absent before Python 3.13. Added a local no-dependency fallback for the already filename-regex-validated upload leaf names, matching Python 3.13+ reserved-name/trailing-dot-or-space semantics. Native `ntpath.isreserved` remains used on Python 3.13+.
- Added a self-contained regression test for reserved upload names (CON, com1.txt, NUL, COM², trailing-dot/space, normal.csv).

### Re-verification (EW-07)

- Windows Python 3.14: tests and CI smoke pass; native reserved-name behavior unchanged.
- WSLg Ubuntu 24.04 / Python 3.12.3: Server imports and starts from the shipped canonical archive; headed Chromium Server rows are recorded in separate EW-07 evidence. See EW-07 Audit addendum report.

## 0.1.0-ew07-rc.1 — local GitHub-preparation candidate — 2026-12-25

**Status:** candidate only; not published, not product acceptance. This change adds repository governance and CI preparation on top of the accepted `0.1.0-ew06` Audit baseline. It changes no tracked runtime code or claiming evidence.

### Added

- Apache-2.0 `LICENSE` and `NOTICE`; explicit project license choice for Audit (other EDWall projects keep their own licenses).
- Local repository hygiene: `.gitignore` for `.local`, legacy fixtures, internal evidence, caches, local state and secrets; `.gitattributes` for consistent text/binary handling.
- Read-only `.github/workflows/ci.yml` (contents: read; no publish/deploy/release trigger), `requirements-dev.txt`, `tools/ci_check.py`, `tools/scan_secrets.py`, and self-contained `tests/EW07/` smoke tests.
- This changelog/release notes and an updated standalone README (English plus Russian summary).

### Verified in EW-07

- Local-only git repository initialized on branch `main`; no remote is configured. Local commit and candidate tag are recorded in EW-07 evidence.
- High-confidence secret scan over tracked files: zero unresolved findings (details in EW-07 evidence, outside Git).
- Clean-copy CI-equivalent run and self-contained smoke tests: exit codes and log hashes are in EW-07 evidence, outside Git.
- The accepted `0.1.0-ew06` canonical archive/record (`archive 35f54bb4…7a526`, record `709896b8…bfab51`) and its evidence were not modified. Its runtime/test code is the baseline for this candidate.

### Known limitations and non-claims

- Training-structural only; no production acceptance, publication, deployment or formal certification is claimed.
- Server is loopback-only local SQLite authentication: no TLS, SSO or LAN. Local accounts are training auth.
- Portable is a local HTML file for desktop Chrome/Edge; no physical-phone claim. Formal WCAG/NVDA/JAWS certification is not claimed; EW-07 accessibility findings are tracked separately.
- The full repository pytest suite needs local synthetic fixtures in `legacy/` and `.local/` that are intentionally excluded from the tracked repository. Public CI runs the self-contained `tests/EW07` smoke set only. The prior 245-pass working-copy result is not represented as a clean-clone result.
- Update/rollback evidence is reused EW-05 baseline evidence; no new in-place upgrade/rollback of this repository change is claimed.

## Baseline — 0.1.0-ew06 (accepted training-structural Audit candidate)

Accepted canonical release archive `Audit-0.1.0-ew06.zip` sha256 `35f54bb4e1cfcdfa8872f382c6e66ac4c7ce5988ebd62b27839b195e2097a526`; canonical `RELEASE-RECORD.json` sha256 `709896b8302634cc15b24cace210c919db456825e3728dccb226a59683bfab51`; Portable HTML sha256 `5fafffdea3b378f13a409236962edb6b18a0815c97c4b27df4fe0269ec1cbc2d`. These artifacts and their evidence remain outside the tracked repository and are not republished here.
