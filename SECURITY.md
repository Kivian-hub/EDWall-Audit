# Security policy — EDWall Audit

## Scope

Use this alpha for local testing. There is no monitored public security contact or production certification.

## Reporting a vulnerability

Report findings privately to the owner through the agreed project channel. Omit passwords, original documents and exploit details from public issues.

Give the version or commit, edition, steps using synthetic data, observed impact and suggested containment. Keep reports offline.

## Security limitations

- Audit Server is loopback-only (`127.0.0.1`) with local SQLite PBKDF2-HMAC-SHA256 accounts (12–256 char passwords); no TLS, SSO, or LAN support is claimed.
- Local checks, file hashes and the software inventory cover specific tests only.
- The owner retains the detailed test logs separately.
