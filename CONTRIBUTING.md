# Contributing to EDWall Audit

Thank you for considering a contribution. This is a training-structural candidate; never claim production acceptance, publication or security certification.

## Ground rules

- Work offline with synthetic data only. No real working project data, credentials, personal data or local absolute paths in commits.
- Respect the local-only publication boundary: do not add publishing, deployment, remote-upload or network-dependent steps.
- Keep all runtime and UI labels in English by default; Russian translations stay separate. Do not claim broader AT/WCAG coverage than the evidence supports.
- For a security issue, follow [SECURITY.md](SECURITY.md) instead of opening a public issue with exploit details.
- Changes need focused tests; evidence belongs outside tracked source (for example under the ignored local evidence directory).

## Development checks

From the repository root (Python 3.12+):

    python -m pip install -r requirements-dev.txt
    python -B tools/ci_check.py
    python -B tools/scan_secrets.py --tracked

The public CI runs only self-contained smoke checks. The full working-copy test suite additionally needs local `legacy/` and `.local/` fixtures that are intentionally excluded. Do not describe the clean-clone smoke as the full suite.

## Pull requests

Use the pull-request template. Explain exact commands, exits, scope and residual limits. Do not modify accepted EW-06/EW-07 release evidence.

By contributing, you agree your contribution is provided under Apache-2.0 (see [LICENSE](LICENSE)).
