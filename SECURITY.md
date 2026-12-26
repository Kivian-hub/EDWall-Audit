# Security policy — EDWall Audit

## Status of this candidate

This repository is a **private pre-release / training-structural candidate** (not production-ready and not certified). It has no publicly monitored security contact yet; do not assume a production security boundary.

## Reporting a vulnerability

Do not open a public issue containing exploit details, secrets, or working data. Report privately to the repository owner through the agreed project channel (or GitHub private vulnerability reporting once the repository is made public). Do not invent or disclose a public email address.

Include: affected version/commit or edition (Portable/Server), reproduction steps on synthetic data, observed impact, and suggested containment. Keep reports local/offline.

## Security limitations

- Audit Server is loopback-only (`127.0.0.1`) with local SQLite PBKDF2-HMAC-SHA256 accounts (12–256 char passwords); no TLS, SSO, or LAN support is claimed.
- This candidate is training-structural only. Evidence hashes, SBOM, fuzz smoke runs, and offline checks do not prove absence of vulnerabilities.
- Policy and evidence details live outside tracked source where they contain local evidence artifacts.
