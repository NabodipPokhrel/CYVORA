# CYVORA — Hackathon demonstration

**Trust the Digital. Protect the Real.** · v0.6.0

## Seven-minute live flow

Prepare the running Codespaces preview or local server. Open /demo in the public tab.
Create a separate admin account using the CLI (see README), and prepare separate browser profiles for the business and consumer. Use only fictional example identities. On a private Codespaces port each profile may also need to be signed in to GitHub. Do not reuse the same application login in multiple roles.

| Time | Demonstration |
|---|---|
| 0:00–0:40 | Explain the problem: Nepal-focused digital safety, suspicious payment and impersonation messages, and trustworthy business discovery. |
| 0:40–1:35 | Download the fictional scholarship screenshot at /demo, open /scanner, choose Image, upload and analyze. Show extracted text, heuristic risk score, matched warning signs and safer actions. |
| 1:35–2:15 | Check https://scholarship-claim.example/verify using URL analysis; explain why reserved demo domain lookups may be unavailable. A certificate alone does not guarantee trust. |
| 2:15–2:50 | Open /emergency and banking guide; point out official reporting links, not automated refunds. Open /community?mode=demo for explicitly fictional trends and /awareness for a practice question. |
| 2:50–4:30 | Register/sign in a fictional business, publish a profile in /business/launchpad, choose a simulated premium subscription, upload representative and registration samples from /demo, submit for review. |
| 4:30–5:45 | Switch to admin /admin/reviews. Start review, independently confirm identity evidence and document evidence, approve the demo passport. Payment cannot bypass review. |
| 5:45–6:25 | Back in the business account, show QR and public live verification. Start a sponsored demo promotion and check its SPONSORED label in /directory. |
| 6:25–7:00 | Have the consumer submit a private rating/category, show the business's owner-only feedback analytics and respond. Close with roadmap and disclosure of prototype limits. |

Optional extended demo: two fictional consumer accounts consent to a trusted contact or family connection, send an in-app alert, acknowledge and disconnect. Show how a consumer submits a structured incident report and an admin moderates it.

## Architecture

```mermaid
flowchart TD
    A[Browser: HTML / CSS / JavaScript] --> B[FastAPI route layer]
    B --> C[Role permissions, session and CSRF checks]
    C --> D[SQLAlchemy / SQLite]
    B --> E[Local scam heuristics and Tesseract OCR]
    B --> F[Bounded DNS, TLS and RDAP checks]
    B --> G[Optional configured AI explanation]
    C --> H[Trust review, QR, community moderation and feedback]
    H --> D
```

GitHub repository -> Codespaces dev container -> install pinned dependencies -> Uvicorn -> HTTPS forwarded port 8000. GitHub Actions verifies the same source with Linux and Windows tests and real-server smoke checks. Database and credentials stay outside Git.

## Business model and social impact

- Core consumer scanning, safety, community, learning, directory and public verification are free.
- Free basic business listing, paid-format demo verification subscriptions, and clearly labeled sponsored placements or Growth Pro.
- Payment never guarantees review approval.
- Privacy-minimized reports and structured feedback, local screenshot OCR, separate account role permissions, Nepal-focused emergency guides and voluntary family safety.
- Future opportunities: real payment providers and verification standards, consented notification delivery, organizational services and audited APIs. These are not implemented live commercial services.

## Honest limits

This is a hackathon application, not a certified fraud detector, police service or identity provider. Risk scores are heuristics; no output guarantees safety. OCR may misread text. Live external signals can be unavailable. Optional paid AI requires your own configuration. All payments, verification evidence and demo intelligence are fictional; even local reports are self-declared and moderated, not national crime statistics. Trusted-contact alerts only work in-app. Database is not encrypted and public/demo hosting is not suitable for real identity documents. Email ownership verification, MFA, production data protection, independent verification standards and security review remain future work.
