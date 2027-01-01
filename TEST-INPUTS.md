# Reproducing Audit checks

Run from the Audit root with Python 3.12 or later. The full current suite uses tracked synthetic inputs and the documented dependencies below. Historical evidence is tested separately.

| Command | Required inputs | Scope |
|---|---|---|
| `python -B -m pytest -rs` | pytest 9.1.1 | Standalone reconciliation, readers, ledger, review and security |
| `python -B tools/ci_check.py` | Same plus Node.js 20+ | Standalone tests, compilation, SVG parsing and Portable date boundaries |
| `python -B tools/verify.py integration` | Contracts 0.1.5.dev6 and browser tools | Package exchange, conflict review and offline Portable |
| `python -B tools/verify.py all` | All current dependencies | Standalone and integration together |
| `python -B tools/verify.py historical` | Original verification pack with the sibling layout | Authenticity and legacy reproductions |
| `python -B tools/verify.py with-archives` | All of the above | Both runs with independent exit codes, nonzero if either fails |

Append `--junitxml PATH` to a verify command. The combined run uses PATH for current tests and adds `-historical` before the suffix for the archive report. Preserve raw logs and exit codes as well. The explicit [archive list](tools/archive-tests.txt) prevents accidentally treating new tests as historical. Standard rules and issue lifecycle checks use the same assertions in both runs. The runner explicitly selects the two input sets in separate processes. No missing artifact, dependency or browser is treated as a passing or skipped check.

## Required release checks

The public CI job runs the standalone checks and writes `.local/standalone-ci.xml` by default. Use `--junitxml PATH` for a separate report. The offline release check requires `python -B tools/verify.py all --junitxml .local/current.xml` with the installed dependencies. This includes all [required integration cases](tools/integration-cases.json), including each parameter combination. Compare the actual case identifiers when updating that inventory. A replacement with the same test count can still lose coverage.

Both commands check `test_*.py` and `*_test.py` files against `pytest.ini`, the [scope list](tools/test_scopes.json) and the archive list. Add a new standalone file to an existing test directory or declare its path in `pytest.ini`. Keep integration modules under `tests/integration` and register their expected cases. The scope value `additional` identifies archive-only files. A missing module, an empty module, or a skipped required test fails the check. The console and the XML report retain skip reasons. Historical checks require their original evidence and have a separate result.

## Installation for a clean checkout

Use a fresh environment and an authorized local wheel directory containing edwall-contracts 0.1.5.dev6, pytest 9.1.1 and dependencies. To build Audit, also supply setuptools 77.0.3 or later and the wheel builder. If building Contracts too, use the matching source checkout in a sibling directory. No sibling source checkout is required to run current tests after installing the wheels.

```powershell
# Optional when you already have the two wheels
python -m pip wheel --no-index --no-build-isolation --wheel-dir "$env:EDWALL_WHEELS" ../Contracts .
python -m pip install --no-index --find-links "$env:EDWALL_WHEELS" edwall-audit==0.1.0rc9 pytest==9.1.1

# Set NODE_PATH to local node_modules containing the Playwright package.
# This example assumes it has already been provisioned under .local/browser.
$env:NODE_PATH = (Resolve-Path .local/browser/node_modules).Path
$env:EDWALL_BROWSER = "chrome"
node -e "console.log(require('playwright/package.json').version)"
python -B tools/verify.py all --junitxml .local/current.xml
```

Use Node.js 20+ and the JavaScript package `playwright` (tested with 1.62.1). To install from a populated npm cache, run `npm install --offline --ignore-scripts --no-audit --no-fund --prefix .local/browser playwright@1.62.1`. Set `EDWALL_BROWSER` to `chrome` or `msedge` to use an installed browser. Leave it unset for a preinstalled Playwright Chromium. For a visible window on an interactive desktop set `EDWALL_HEADED=1`. The browser runs offline with a fresh profile. Its screenshot, checksums, restored model and downloaded receipts are in the pytest temporary directory. Use `--basetemp` with direct pytest only on a new disposable path.

## Current fixtures and invariants

[Inventory v1](tests/fixtures/manifest-v1.json) pins synthetic work tables, reader samples and the requirements and model packages. The independent test pin is separate from both envelopes. Never derive production trust from an incoming envelope. For comparisons, claims accept `valueType` of `text` (default) or `decimal` and an optional `unit`. Text preserves leading zeroes. Distinct units require review. Conflict records retain raw inputs and locators.

[Inventory v2](tests/fixtures/manifest-v2.json) pins the following additional synthetic inputs. The new fixture hashes identify this rehearsal only.

* [Passport](tests/integration/test_passport.py) checks E03 → E02, full Standard 1.1.0 tables in R2/R3 XLSX against an R1 CSV ZIP, exact snapshot changes, the prior receipt and the distinction between acknowledgment and acceptance. Missing parents, swapped attachments and training access fail closed.
* [Conflict review](tests/integration/test_conflict_review.py) reconstructs two model revisions and the training return. It verifies scene roots, distinct numeric values, missing units and values, decision roles and evidence links. Repackaged independent or adjudicated claims are rejected.
* [R4 projection](tests/integration/test_r4_projection.py) rebuilds R2 through R4 from observations, checks immutable manifest and payload pins, and permits only the agreed 90 kW value and the existing link. Missing and changed parents and disputed agreements fail.
* [Portable](tests/integration/test_portable_cycle.py) builds the current HTML, checks interrupted R2 intake and replay, relocates the project and compares downloaded bytes with the Python registry. Every run creates fresh evidence.
* [Portable handoff](tests/integration/test_portable_handover.py) uses an independent local test peer to check packet integrity, a receipt, a returned comment, manual fallback and invalidation after an input change. A release-pair browser check still requires the actual receiver.
* [3D tag register](tests/integration/test_portable_tag_register.py) generates an inline-text workbook with a worksheet larger than 32 MiB and checks the final row and rejection boundaries. It requires no original project file.
* The STD-1/STD-2 scenario and two equipment/load revisions exercise data and rule changes, reopenings, absence review and separation of duties.

## Historical evidence

Use a fresh sibling layout for each rehearsal. Long-term replay needs the archived audit evidence, a matching Standard publication, exchange fixtures and the corresponding 3D responses. Keep originals read-only. Record independent hashes for the source tree, test environment, historical application, manifests, decisions, screenshots and receipts before replay.

The archived browser run records absolute file URLs. After relocation, replay it in a fresh copy with the exact historical application bytes and store the new output separately. A new screenshot, synthetic decision or newly approved revision cannot replace the original evidence for the interactive Chrome, revision, conflict or publication checks. The archive command retains the original assertions and hashes.
