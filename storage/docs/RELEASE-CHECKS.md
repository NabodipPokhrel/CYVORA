# Part 6 release verification

- Fresh pinned Python 3.12 Linux environment: requirements installation and dependency consistency.
- 83 automated tests, including earlier authentication, scanner, OCR, URL/IP guard, trust review, QR generation, promotions, community and family workflows plus final cloud configuration, error recovery, status/demo routes, feedback permissions/withdrawal, schema upgrade and QR-origin checks. One non-blocking TestClient deprecation warning.
- Real server smoke: fresh temporary SQLite file; version 0.6.0, 20 public routes, 6 protected routes, 404 recovery, message analysis and actual scholarship OCR.
- Codespaces launcher simulated using CODESPACES, CODESPACE_NAME, and GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN. Confirmed startup, duplicate-start prevention, exact allowed forwarded host, rejection of untrusted hosts, same-origin paths, HSTS and secure host-only form cookies.
- Real Chromium browser (local Linux): OCR from fictional scholarship image, consumer/business registration, administrator sign-in, published profile, sponsored campaign, simulated Premium subscription, two sample documents, submission, four independent review stages, public verification/QR image, structured private feedback and business response.
- 100 responsive checks across 20 real public and protected pages at 320, 390, 768, 1024 and 1440 pixels; no horizontal overflow and no JS page errors recorded. Prior Part 5 community/consent browser flow and 40 responsive checks passed; its tests remain in this release.
- JavaScript syntax and shell syntax checks.
- GitHub-ready archive is source-only (wheelhouse intentionally excluded); .github/, .devcontainer/, .env.example, OCR models and demo fixtures are included. No actual credentials, database, local environment or private uploads.
- Native Windows execution, actual GitHub Codespaces container and Actions runs have not been executed here. They are configured for the user's GitHub repository. Live external DNS/TLS/RDAP and paid AI availability are not assumed. Review the explicit limitations in README before any public deployment.
