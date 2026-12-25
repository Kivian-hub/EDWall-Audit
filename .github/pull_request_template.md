## Summary

Describe the change and why it is needed.

## Verification

- [ ] I ran `python -B tools/ci_check.py` (local smoke) and recorded exit code.
- [ ] I ran `python -B tools/scan_secrets.py --tracked` when repository metadata changed.
- [ ] I used synthetic data only and removed credentials, personal data and local absolute paths.
- [ ] I updated README/CHANGELOG or explained why no documentation is needed.
- [ ] I did not add remote/network/publish steps or overwrite accepted release evidence.

## Tests / evidence

List exact commands, exit codes and evidence paths (outside Git if large). State untested limits explicitly.

## Risk and compatibility

Describe affected editions (Portable/Server), roles, languages/themes/widths where relevant, and known limitations.
