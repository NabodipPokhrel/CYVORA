# CYVORA — Part 6 · Integrated GitHub Release

**Trust the Digital. Protect the Real.** · v0.6.0

A self-contained FastAPI project for the Nepal cybersecurity hackathon. All six development phases are included: professional responsive UI, separate consumer/business accounts, scam scanner and website checks, Trust Passport and launchpad, community and emergency safety, and final integration. Part 6 adds a guided demo with fictional files, a friendly system status and error pages, same-origin links and secure hosted-preview cookies, private business feedback/complaint responses with analytics, automatic Codespaces setup and cross-platform GitHub Actions tests.

## 1. Run the full application directly from GitHub

**Use GitHub Codespaces, not GitHub Pages.** CYVORA needs a running Python server and SQLite database. GitHub Pages only serves static sites, so no Pages setting will enable the full backend. Codespaces runs the actual backend in a GitHub-hosted development environment; keep its forwarded port private unless intentionally sharing a temporary fictional-data demonstration. Codespaces usage is subject to your GitHub account quota and billing. It stops on inactivity and is not permanent public hosting. No repository has been created or pushed automatically.

### Upload the project to a new GitHub repository

1. Extract the complete ZIP into a **new** folder (e.g. CYVORA-Final).
2. In GitHub create a **new empty repository** named CYVORA. Prefer private for development. Do not initialize it with a README, .gitignore or license. (If you already have a repository, use a new branch or backup first; do not overwrite an existing project.)
3. In VS Code open the folder containing this README, requirements.txt, app, .github, and .devcontainer. In PowerShell run:

```powershell
git init
git add .
git commit -m "Part 6 completed - CYVORA final integration"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/CYVORA.git
git push -u origin main
```

Replace YOUR-USERNAME with your real GitHub username and use the actual repository URL if named differently. Sign in through Git's supported authentication flow when prompted. If Git asks for an identity, configure your own name/email using the displayed Git instructions. Never commit .env, database files, real documents or API keys. Dot-directories are important: .devcontainer and .github must be at the repository root. Uploading only the ZIP as a file will not run the project.

### One-click launch in the browser

1. Open the repository on github.com.
2. **Code → Codespaces → Create codespace on main**.
3. Wait for the dev container to install Python requirements and launch CYVORA.
4. In the web IDE choose **Ports → 8000 (CYVORA web app) → Open in Browser**. A private HTTPS preview opens. Use this URL, not your computer's localhost.
5. The runner uses GitHub's CODESPACE_NAME and GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN to configure the trusted hostname, secure cookies, and QR verification origin. No manual domain change is needed. The QR links to that exact codespace while running; a private port may require GitHub authentication on a phone.

The first launch downloads pinned dependencies from the package index. This GitHub-oriented source archive does not contain the optional Windows wheelhouse, which keeps the repository small. English and Nepali OCR language models are included.

If the port is not ready, open the Codespaces terminal and run:

```bash
bash scripts/setup.sh
bash scripts/codespaces-start.sh
```

Or, for a foreground server (stop a previously running CYVORA server first):

```bash
bash scripts/run.sh
```

The background log is .cyvora/server.log. The launcher checks health before starting a second server. To stop the background server: inspect the PID from .cyvora/server.pid, then run `kill "$(cat .cyvora/server.pid)"` only if that PID is the running CYVORA process. Restart with `bash scripts/codespaces-start.sh`. If the project configuration changes, use the Codespaces **Rebuild Container** command. Stop the Codespace after the demo to avoid unnecessary usage.

To create the local demo administrator in Codespaces (set your own unique test password, no default password is shipped):

```bash
.venv/bin/python -m scripts.create_admin --email admin@example.com --name "Demo Admin"
```

Open /admin/login on the forwarded HTTPS site. Use separate browser profiles for consumer, business and admin; private ports may require all profiles to be authenticated to GitHub first.

### GitHub Actions

The included .github/workflows/ci.yml triggers on pushes, pull requests and manual dispatch. It uses a Python 3.12 matrix on Ubuntu and Windows, checks dependency consistency, runs pytest, then starts a real server with a fresh temporary SQLite database and exercises health, public/protected routes and sample OCR. View results on the repository's Actions tab. The configuration has been validated locally; GitHub-hosted jobs will run after upload.

## 2. Run locally in VS Code (optional)

The package is standalone; no prior CYVORA parts are required. Use Python 3.12 (64-bit) and internet access for initial package installation. Extract it before opening the folder in VS Code. On Windows:

```powershell
.\START-CYVORA.cmd
```

The launcher creates .venv, installs requirements, creates .env if absent, and starts port 8000. It preserves existing .env and SQLite DB.

Manual commands if needed:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000/ after startup. Use `bash scripts/setup.sh` then `bash scripts/run.sh` on Linux. If port 8000 is busy, stop your previous server with Ctrl+C. For a local alternate port use `.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8001` and set PUBLIC_BASE_URL=http://127.0.0.1:8001 in .env before starting so QR links use the correct port. Codespaces uses port 8000.

## 3. Part 6 demonstration and integration

- **/demo**: guided hackathon flow, downloadable fictional scholarship screenshot and two trust-document samples.
- **/status**: readable system status; **/health**: machine-readable version/database availability.
- **/consumer/feedback**: private structured customer experience, with one record per published business and withdrawal.
- **/business/feedback**: own business's private feedback/issue inbox, preset response statuses and counts/average rating. These are unverified, current feedback submissions, not verified purchases or public ratings. The receiving business does not see consumer contact details. No free-text complaint or tracking data is collected. The consumer sees the business's response; it is not proof of resolution. Data is stored in local, unencrypted SQLite; use fictional examples. Feedback is separate from Trust Passport review and advertising.
- **Friendly errors:** HTML recovery navigation for failed browser requests and generic JSON errors for API validation/server failures. HTTPS-hosted preview uses secure host-only cookies; same-origin relative paths avoid dependence on arbitrary proxy headers.
- **Additive database schema v5**: a new business_feedback table. Existing version 1–4 installations migrate automatically on startup; use a fresh demo database or take a backup before migration.
- **Full demo instructions:** docs/HACKATHON.md. No API key is required for core local operations.

## Part 5. Emergency and community safety demonstration

### A. Public emergency center

Open /emergency on the active local or forwarded Codespaces URL. No sign-in or API key is required. Choose one of nine guides covering Facebook, Instagram, email, banking, eSewa, Khalti, SIM incidents, impersonation and online shopping. Each has an immediate-action message, temporary interactive response checklist and official links. The reporting panel links to Nepal Police Cyber Bureau and Nepal Rastra Bank. Official sources were checked on 26 December 2026; follow current provider instructions, not old screenshots. CYVORA does not submit official complaints, block accounts, freeze funds, recover money, contact providers or dispatch emergency responders.

### B. Community reports and privacy-minimized intelligence

1. Register and sign in as a consumer. Open /consumer/reports.
2. Select a suspected incident category, province and district. Confirm this is your own experience and submit. There are no free-text fields, names, contact details, exact addresses or evidence uploads. Reports are linked privately to your account to allow limits and withdrawal.
3. In a separate browser profile or incognito window, sign in as an administrator (see Part 4 admin setup below) and open /admin/community.
4. Approve a structured report for aggregation, or reject it. Approval is moderation, not an official or factual confirmation that a crime occurred. An administrator can also remove an approved report from totals.
5. Open /community. Only approved reports from active accounts are counted. The public dashboard suppresses the overall total and each location or category group until at least **three distinct reporting accounts** contribute; it does not publish individual reports. Select a province to view district-level counts. Withdraw your own report at any stage; the aggregates update.
6. For an immediate visual demo, select Illustrative demo on /community or open /community?mode=demo. The fictional sample dataset is prominently labeled and kept entirely separate from local reports.

Each account is limited to 3 new submissions per Nepal calendar day (withdrawal does not reset this limit) and 30 retained reports. This is a prototype with self-reported data, not official Nepal crime statistics. Group thresholds reduce disclosure risk but are not differential privacy, do not guarantee anonymity, and may permit inference using multiple aggregates. The local database is not encrypted. Do not use real sensitive data or treat self-declared accounts as verified distinct people.

### C. Trusted-contact alerts and family check-ins

1. Register **two different consumer accounts** using fictional emails and names. Use separate browser profiles or an incognito window, because a browser profile shares login sessions.
2. In account A open /consumer/safety. Select Trusted contact or Family safety contact, confirm and create a code. Copy the one-time 43-character invitation before refreshing; only its digest is stored. Invitation expires in 48 hours.
3. In account B open /consumer/safety. Paste the code, select Check invitation, confirm the known account name and connection type, then consent to accept. No connection exists until B accepts. The code cannot be reused or accepted by A.
4. Either connected person can send a preset incident notice to the other. Family connections also support requesting a voluntary check-in or saying you are okay. The recipient sees the notification in their in-app safety inbox after opening or refreshing it and can acknowledge it. Both parties see shared notification history.
5. Either participant can disconnect, which revokes future delivery and removes that connection and its associated alert history. A pending invite can be cancelled. No location, phone number, contact list, private message or monitoring data is collected.

This is an in-app demonstration, with real persistence and mutual consent between two local accounts. **No SMS, email, push, live tracking, external notification or emergency dispatch is integrated.** No automatic relationship inference, parental surveillance or guarantee of safety. Use another reliable channel if urgent; an acknowledgment is not confirmation that an incident has been resolved.

### D. Cyber Awareness Simulator

Open /awareness, even as a guest. Complete six fictional scenarios involving scholarships, jobs, shopping, payment verification, impersonation and SIM safety. The server grades all answers, returns a score out of six and explains the safer choices. Use Try again to reset. Answers and scores are not persisted. All situations are fictional and there are no working scam links.

### Part 5 routes and APIs

| Path | Access / purpose |
|---|---|
| /emergency | Public emergency response and reporting center |
| /emergency/{topic} | Public guide and temporary checklist |
| /community and /community?mode=demo | Public local aggregates or explicitly fictional demo |
| /api/community/statistics?province=Koshi | Public privacy-thresholded JSON |
| /consumer/reports | Consumer-only create / withdraw own reports |
| /admin/community | Administrator-only aggregate-inclusion moderation |
| /consumer/safety | Consumer-only opt-in contacts, inbox and alert history |
| /consumer/family | Consumer-only family safety section |
| /awareness | Free public simulator |
| POST /api/awareness/grade | Quiz score (no storage; X-CYVORA-Quiz: 1 header) |

Role-protected JSON writes require a valid session and matching X-CYVORA-CSRF header. See /docs for exact schemas.

- POST /api/community/report, /api/community/report/withdraw
- POST /api/admin/community/moderate
- POST /api/safety/invite, /api/safety/invite/preview, /api/safety/invite/accept
- POST /api/safety/alert, /api/safety/acknowledge, /api/safety/disconnect

### Source changes

Part 5 added app/services/safety_content.py, app/services/safety_service.py, app/routers/safety.py, app/templates/safety/ (emergency, guide, community, reports, moderation, connections and awareness), app/static/js/safety.js, and tests/test_safety.py. The database schema adds community_reports, community_report_quotas, safety_connections and safety_notices, with an additive version-4 marker migration. Existing profile, authentication, scanner, document-review and passport tables remain intact. Homepage, consumer/admin workspaces, navigation, CSS and test version assertions were updated.

### Official source references

The application directly links to these official resources; no live API integration is implied.
- Nepal Police Cyber Bureau: https://cyberbureau.nepalpolice.gov.np/report-cyber-crime/ and https://cyberbureau.nepalpolice.gov.np/about-us/contact-us/
- Nepal Rastra Bank grievance portal: https://gunaso.nrb.org.np/
- Meta recovery guidance: https://www.meta.com/help/policies/539039418231124/ ; Facebook recovery: https://www.facebook.com/hacked ; Instagram: https://www.instagram.com/hacked/
- Google account help: https://support.google.com/accounts/answer/6294825?hl=en
- eSewa support: https://blog.esewa.com.np/contact-us ; disputes: https://blog.esewa.com.np/report-fraud-and-misuse
- Khalti support: https://khalti.com/contact/
- Nepal Telecom: https://www.ntc.net.np/post/contact-info ; Ncell: https://www.ncell.com.np/en/individual/contact-us

No API keys or external packages are required by the Part 5 modules. Opening a provider's official website requires internet.

## 2. Part 4 demo workflow

### A. Create a business profile

1. Register at /business/register on the active local or forwarded Codespaces URL with a fictional name and test email.
2. Sign in at /business/login using your chosen 12–128 character test password.
3. Open Business Launchpad (/business/launchpad). Enter name, category, province, district, description and products/services. Check Publish and save. All published fields are public.
4. The fictional business appears at /directory. New Business Spotlight includes accounts whose profiles were first published within the past 30 days; it is not evidence of a company's legal formation date.

### B. Select a demo subscription and submit documents

Open Trust Passport (/business/trust). The three configurable plans are:

| Plan | Default demo price per 365 days | Features |
|---|---:|---|
| Business Basic | NPR 0 | Free public profile |
| Trust Passport Premium | NPR 999 | Eligibility to apply for independent review |
| Business Growth Pro | NPR 1,999 | Same verification eligibility; included demo sponsored campaign |

No payment gateway is connected. Prices and durations are example configurable demo values, not actual charges or guaranteed future business prices. Selecting a paid plan never issues a passport automatically. Approval always requires the same review steps. An already issued certificate does not renew automatically if the subscription is renewed.

Upload two different fictional documents. Use the included files:
- `tests/fixtures/trust-demo/representative.png` (fictional demo representative)
- `tests/fixtures/trust-demo/registration.png` (fictional demo business)

To match the fixture, set name Demo Himalayan Studio, province Koshi, district Morang, category Professional services. These images are deliberately marked fictional and are not official documents. Accepted formats: PDF, PNG and JPEG, up to 4 MB each; images up to 12 megapixels. Image uploads are decoded and re-encoded as JPEG. PDFs are stored as opaque files and never rendered by CYVORA; file signatures alone do not establish PDF validity or safety. Do not upload real identity records.

Select the declaration and submit. The application status becomes Application submitted. During review, identity fields and documents are locked. A rejected application can be corrected and resubmitted.

### C. Create an administrator and review

Open a second VS Code terminal in the same folder. Run:

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin --email "admin@your-domain.com" --name "CYVORA Admin"
```

Use a unique test email and enter a 12–128 character password when prompted. Sign out of the business account or open a separate browser profile/incognito window. Go to /admin/login, sign in, and open the review queue (/admin/reviews).

Select the submitted application, then complete the steps in order:
1. Start review.
2. Independently review the fictional representative document; confirm identity reviewed.
3. Review the fictional registration evidence; confirm documents reviewed.
4. Approve demo passport only if evidence is consistent and the subscription is active.

The status now becomes Active. For insufficient or inconsistent evidence, reject with a reason. The business can correct documents and resubmit. An active passport may also be suspended with a reason. Expired and suspended passports retain their public record but no longer display an active badge. Reissuance after suspension or expiry is intentionally not included in this minimum prototype.

### D. Public verification

Sign back in as the business. The Trust Passport page now shows the unique QR code, certificate code, date issued and expiry date. Save the QR or print the certificate. Click Open verification page to check the latest status. The public page /verify/{code} and /api/verify/{code} need no account or payment. /verify allows manual entry of the 43-character certificate code.

The QR is generated locally using qrcode. Its destination is PUBLIC_BASE_URL plus /verify/ and the unique unpredictable certificate code. Do not trust a screenshot alone: check the live public record. The public API does not expose emails, internal account IDs, document contents, hashes or private review notes.

**Phone scanning on the same Wi-Fi (optional):** 127.0.0.1 always refers to the device opening it. The default QR link works on the server PC, not a separate phone. For a controlled local demo with synthetic data only, run `ipconfig` to find your PC's private IPv4 address; edit .env to include your actual address. Example only:

```dotenv
PUBLIC_BASE_URL=http://192.168.1.25:8000
ALLOWED_HOSTS=127.0.0.1,localhost,192.168.1.25
```

Replace 192.168.1.25 with your PC's address. Stop the existing server and run:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Connect both devices to a trusted private Wi-Fi network and open the configured address on the phone before scanning. Allow Windows Firewall access only for the private network if required. Do not expose the development server to the internet, untrusted Wi-Fi, or real sensitive data. Return to the localhost configuration after the demo. A real deployment needs HTTPS, hardened access controls and the real public domain.

### E. Business advertising

Return to Business Launchpad. Publish the profile, fill promotion headline/message and confirm a simulated campaign. Default demo cost NPR 499 for 30 days; a current Growth Pro subscription includes the campaign, capped by its expiry. You can pause, resume, or replace the campaign. Promotion is presented separately in the public directory and explicitly marked SPONSORED. Expired, paused, or hidden-profile campaigns are not shown. Unverified businesses may advertise but remain clearly unverified. Ad spending never changes review status, queue ordering or the approval criteria.

## 3. Routes

| Path | Access |
|---|---|
| / | Public |
| /scanner | Public scan: message, phone, email, URL, screenshot |
| /website-checker | Public DNS/TLS/registry checks |
| /consumer/register, /consumer/login | Consumer account |
| /business/register, /business/login | Business account |
| /consumer/dashboard | Consumer only |
| /business/dashboard, /business/trust, /business/launchpad | Business only |
| /admin/login, /admin/dashboard, /admin/reviews | Admin only |
| /admin/reviews/{business_id} | Admin only, submitted applications |
| /directory | Public directory |
| /verify, /verify/{code} | Free public verification |
| /api/verify/{code} and /verify/{code}/qr.png | Public read-only verification record and QR |
| /health, /docs | Development system status and API documentation |

Part 4 JSON mutation routes require a role-authorized session cookie and X-CYVORA-CSRF header matching the session CSRF token. All payloads use application/json. The browser forms handle this automatically. Use /docs for the full body schemas.

| POST route | Function |
|---|---|
| /api/business/listing | Save own profile |
| /api/business/subscription | Select demo plan |
| /api/business/documents | Upload base64 PNG/JPEG/PDF |
| /api/business/documents/remove | Remove draft document |
| /api/business/trust/submit | Apply for review |
| /api/business/promotion | Purchase/pause/resume demo promotion |
| /api/admin/reviews/{business_id} | Review stage transition with revision |

GET /api/trust/documents/{document_id} is accessible only to the owner or an administrator reviewing submitted records. Files download as attachments, are not served publicly, and have no raw filename. A consumer cannot apply for a passport or access documents.

## 4. Earlier Part 3 features

All previous local scan capabilities remain available. Screenshots use bundled English/Nepali OCR; valid PNG/JPEG up to 5 MB and 12 MP. Phone formatting uses Nepal as default region. Email MX and live public website DNS/TLS checks require network. Registry age is supported for .com and .net; no suspicious webpage is downloaded. Private destinations and nonstandard ports are rejected for live checks.

The risk result is a heuristic 0–100 warning score, not a probability of fraud or proof that a contact/site is safe. 0–29 = NO STRONG RED FLAGS, 30–69 = SUSPICIOUS, 70–100 = HIGH RISK. Blank OCR yields INSUFFICIENT EVIDENCE. No sender identity or compromise status is verified. Optional AI explanation requires your own OPENAI_API_KEY and AI_MODEL in .env, internet and explicit opt-in; partially redacted text may be sent to OpenAI. Do not submit confidential data. The AI output cannot override the local score. No paid API calls were made during testing.

## 5. Database and configuration

Default: `storage/database/cyvora.db`. It is created automatically and excluded from Git along with .env. No database from earlier parts is shipped in the archive. New tables are additive, schema marker version 5. The ORM supports a future database configuration but PostgreSQL deployment and migrations are not included.

Part 4 new tables: business_listings, business_subscriptions, trust_applications, trust_documents, trust_review_events, business_promotions. Documents are private SQLite BLOBs, accessible by role/owner checks. They are not encrypted at rest, not malware-scanned, and have no production retention/deletion policy. Use sample documents only. Rejected/draft uploads can be removed. Approved files remain private for the demo.

Configuration is in .env.example. Additional Part 4 settings:
- PUBLIC_BASE_URL: trusted HTTP(S) origin used for QR generation.
- PREMIUM_PRICE_NPR, GROWTH_PRICE_NPR, PROMOTION_PRICE_NPR: configurable positive demo prices.
- DEMO_SUBSCRIPTION_DAYS, DEMO_PROMOTION_DAYS: configured demo durations.

Existing auth uses Argon2id password hashing, server-side opaque revocable sessions, CSRF protection, role checking and bounded request parsing. Registration does not confirm email ownership; recovery/MFA are not included. All trust writes require role and CSRF, are rate-limited and use a single-process write lock; stale admin decisions fail via revision checks. Real production use requires independent verification standards, data protection and retention policy, encrypted storage, malware scanning, real identity/payment integrations, distributed rate limits/transactions, authorization audit and professional security review. Do not deploy this prototype for real identity documents.

## 6. Tests

From the project folder:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: 83 passed, 1 non-blocking TestClient deprecation warning. Tests use an isolated test database; they do not modify your personal SQLite DB. TestClient may show one non-blocking deprecation warning. Earlier account and scanner tests remain included; Part 4 tests cover roles, CSRF, document privacy, profile visibility, forged fields, duplicate documents, subscription gating, admin stages, rejection/resubmission, stale review actions, QR generation, public data minimization, expiry, suspension, inactive accounts, and sponsorship/pause/resume. Part 5 tests cover public guides, distinct-account aggregation thresholds, moderation, withdrawals, daily report quota, invalid inputs, role and CSRF checks, invitation expiry/reuse/self-acceptance, recipient privacy, family consent and check-ins, revocation, quiz scoring and schema migration.

The complete Part 4 workflow passed a real local Chromium browser test (registration, listing, simulated ad and plan, two document uploads, review, QR, public verification, suspension). Layouts were checked at 320, 390, 768, 1024 and 1440 pixels. A separate QR decoder successfully read the generated code and confirmed its expected verification URL.

The Part 5 emergency checklist, six-question awareness quiz, community reporting and moderation, consent-based invitations, private alerts, family check-ins and disconnection passed a real Chromium browser test. All 40 responsive checks across eight pages at five viewport widths passed.

Part 6: all 83 automated tests passed locally; a real Chromium browser test passed screenshot OCR, business registration/publishing, sponsored promotion, subscription and document upload, administrative approval, public QR verification, and the customer feedback response journey. 100 layout checks across 20 pages at five widths (320, 390, 768, 1024 and 1440px) passed without horizontal overflow or JavaScript page errors. The Codespaces lifecycle was simulated locally with the GitHub environment variables, including secure cookies and duplicate-start protection. The actual remote Codespace and GitHub Actions jobs must be run in your repository.

Check /health: expected {"status":"ok","database":"connected","version":"0.6.0"}. Linux x64 installation was tested with the pinned Python 3.12 dependencies. GitHub Actions is configured to test Linux and Windows, but the remote workflow has not yet run in your repository. Live external DNS/TLS/RDAP and optional paid AI are not assumed available.

## 7. Source map

Part 6 adds .devcontainer/devcontainer.json, .github/workflows/ci.yml, .gitattributes, scripts/setup.sh, scripts/run.sh, scripts/codespaces-start.sh, scripts/smoke.py, app/routers/feedback.py, app/templates/system/ and feedback templates, app/static/demo/, tests/test_release.py, tests/test_feedback.py, docs/HACKATHON.md and docs/RELEASE-CHECKS.md. Modified app/config.py, security.py, main.py, views.py, models.py, database.py, routers/pages.py, routers/trust.py, services/trust_service.py, the shared nav/home/error/directory/dashboard templates and CSS. All pinned requirements stay the same; there is no new runtime package.

Part 4 source history:

New files:
- app/services/trust_service.py
- app/routers/trust.py
- app/static/js/trust.js
- app/templates/components/trust_forms.html
- app/templates/business/trust.html, launchpad.html
- app/templates/admin/reviews.html, review.html
- app/templates/directory.html, verify.html
- tests/test_trust.py, tests/fixtures/trust-demo/*.png

Modified: app/models.py, app/database.py, app/config.py, app/main.py, app/routers/pages.py, app/routers/business.py, app/templates/base.html, dashboard.html, business.html, consumer.html, index.html, business/dashboard.html, consumer/dashboard.html, admin/dashboard.html, app/static/css/style.css, .env.example, requirements.txt, constraints.txt, START-CYVORA.cmd, START-HERE.txt, tests/test_auth.py, tests/test_foundation.py. The qrcode dependency and earlier OCR models remain present; install dependencies from requirements.txt. Complete code is included at these exact paths in the archive.

## 8. Git workflow

Use only if you already have a Git repository and your real remote configured. For a fresh standalone folder, set up your repository first; don't overwrite earlier projects or upload private files. Inspect staged changes before committing:

```powershell
git status
git add .
git diff --cached --stat
git commit -m "Part 6 completed - CYVORA final integration"
git push origin main
```

Do not commit .env, user documents, SQLite data, .venv, or passwords. The optional wheelhouse is ignored by Git and omitted from this smaller GitHub-ready source ZIP.

## 9. Release scope

All six planned development phases are included. This is a hackathon prototype, not a production-certified cybersecurity or identity verification service. The remaining future work includes real payment and identity providers, email ownership verification and MFA, production deployment/security operations, notification channels, stronger privacy and abuse prevention, and formal regulatory/security review.
#   C Y V O R A  
 