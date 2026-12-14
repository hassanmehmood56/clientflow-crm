# ClientFlow CRM — Project Tracker

> Living document for our Cloud Computing course project.
> **Course:** Cloud Computing · **Type:** Group project (3–4 students)
> **Last updated:** 2026-11-30. The DevOps/CI-CD progress (§9.1) and outstanding decisions (§13) were synchronized on 2026-12-14.

---

## 1. Project Summary

**ClientFlow CRM** is a web-based Customer Relationship Management and sales
pipeline platform. It lets a small sales team manage contacts, leads, sales
opportunities, and follow-up activities.

The **primary goal of this project is DevOps**, not application complexity. The
official rubric states: *"Application complexity is not the primary evaluation
criterion."* The application is intentionally modest so that the DevOps work —
version control, containerization, two CI/CD pipelines, Azure deployment,
failure recovery, and monitoring — is where we invest our effort.

**Suggested stack:** Python · Flask · SQLAlchemy · SQLite (dev) · HTML/CSS ·
Bootstrap · JavaScript · Git/GitHub · Docker · Docker Hub · Jenkins ·
GitHub Actions · Microsoft Azure.

---

## 2. Scope (LOCKED — Task 1.1 ✅)

**In scope**
- Five functional modules: Dashboard, Contacts, Leads, Sales Pipeline,
  Activities & Follow-ups.
- One simple seeded login (app is not fully public). *Basic auth, not
  enterprise.*
- Full create / read / update / delete on core records.
- SQLite in development; same app runs in a Docker container on Azure.
- Automated tests, Docker, Docker Hub, Jenkins, GitHub Actions, Azure deploy,
  monitoring.

**Out of scope (deliberately, to stay manageable)**
- Multiple user roles / permissions, multi-tenant accounts.
- Email / SMS sending, payment processing, third-party integrations.
- Mobile app, real-time websockets, advanced reporting / BI.
- Anything requiring a paid external service.

---

## 3. Functional Requirements (APPROVED — Task 1.2 ✅)

Legend: **MVP** = must build · **Optional** = only if time allows.

### Module 0 — Authentication
- **FR-A1 (MVP):** A seeded user can log in with email + password; invalid
  credentials are rejected.
- **FR-A2 (MVP):** Unauthenticated users are redirected to the login page.
- **FR-A3 (MVP):** A logged-in user can log out.

### Module 1 — Dashboard
- **FR-D1 (MVP):** Display summary counts: total contacts, total leads, active
  deals, won deals, lost deals, upcoming follow-ups.
  *Adjustment: "upcoming follow-ups" counts **pending** activities whose due
  date is **today or in the future**.*
- **FR-D2 (MVP):** Show a "Recent Activities" list (last 5).
- **FR-D3 (Optional):** Sales overview chart (deals by stage).

### Module 2 — Contact Management
- **FR-C1 (MVP):** Create, view, edit, delete a contact (name, email, phone,
  company, notes).
- **FR-C2 (MVP):** List all contacts in a table.
- **FR-C3 (MVP):** Search / filter contacts by name or company.
- **FR-C4 (Optional):** Single contact detail page with linked activities.

### Module 3 — Lead Management
- **FR-L1 (MVP):** Create, view, edit, delete a lead (name, source, priority,
  status).
- **FR-L2 (MVP):** List and filter leads by status or priority.
- **FR-L3 (MVP):** Convert a lead into a contact.
  *Adjustment: conversion creates a contact using the lead's information and
  **prevents accidental duplicate conversions** (a lead can be converted once).*
- **FR-L4 (Optional):** Assign a lead to a team member (owner text field).

### Module 4 — Sales Pipeline
- **FR-S1 (MVP):** Create, view, edit, delete a deal/opportunity (title, value,
  stage, linked contact).
- **FR-S2 (MVP):** Stages: New → Qualified → Proposal → Won / Lost.
  *Adjustment (FR-S1/S2): deal stage is **editable through the deal form**,
  including setting Won and Lost.*
- **FR-S3 (MVP):** Mark a deal Won or Lost.
- **FR-S4 (Optional):** Kanban board view (deals in columns by stage).

### Module 5 — Activities & Follow-ups
- **FR-T1 (MVP):** Create, view, edit, delete an activity (type:
  call/meeting/task/note, title, due date, status).
- **FR-T2 (MVP):** Mark an activity complete / pending.
- **FR-T3 (MVP):** List upcoming follow-ups (sorted by due date).
- **FR-T4 (MVP — promoted):** Link an activity to a contact.
  *Adjustment: kept simple — an **optional contact dropdown** when creating an
  activity.*

**Optional features (remain optional):** sales overview chart (FR-D3), contact
detail page (FR-C4), lead assignment (FR-L4), Kanban board (FR-S4).

> **Scope guard:** No other features to be added. Scope is frozen at the above.

---

## 4. Non-Functional Requirements (APPROVED — Task 1.3 ✅)

### Security (NFR-SEC)
- **SEC-1:** Passwords stored **hashed** (Werkzeug), never plaintext.
- **SEC-2:** **No secrets** in Git — enforced via `.gitignore`, env vars,
  Jenkins Credentials, GitHub Secrets.
- **SEC-3:** All config read from **environment variables**, not hardcoded.
- **SEC-4:** Every data route requires login.
- **SEC-5:** Pipeline → Azure auth uses **OIDC / federated credentials** where
  supported.

### Performance (NFR-PERF)
- **PERF-1:** Typical list page (~100 records) responds in **< 2 s** on Azure
  free/basic tier.
- **PERF-2:** Docker image uses **slim base** and stays **< ~200 MB**.
- **PERF-3:** Full image build completes in **< ~5 min** in the pipeline.

### Reliability / Availability (NFR-REL)
- **REL-1:** App exposes **`/health` → HTTP 200** for verification & monitoring.
- **REL-2:** **Automated tests must pass** before deployment (quality gate).
- **REL-3:** **Deployment recovery:** redeploy a previous known-good,
  **SHA-tagged** image to restore service within a few minutes.
- **REL-4:** Availability verified after each deploy via public URL / `/health`.

### Usability (NFR-USE)
- **USE-1:** Responsive UI (Bootstrap), works on current Chrome/Edge/Firefox.
- **USE-2:** Consistent navigation across modules.
- **USE-3:** Clear success/error feedback (flash messages).

### Maintainability (NFR-MAINT)
- **MAINT-1:** Organized structure (app, models, routes, templates, tests).
- **MAINT-2:** Dependencies **pinned** in `requirements.txt`.
- **MAINT-3:** **README** documents setup, run, test.
- **MAINT-4:** Tests in dedicated `tests/` folder; meaningful commits.

### Portability (NFR-PORT)
- **PORT-1:** App runs **identically** locally, in Docker, and on Azure — same
  image.
- **PORT-2:** No OS-specific code; runs in a **Linux container**.
- **PORT-3 (refined):** Database configuration is **environment-based**. SQLite
  is used for **local development**; **Azure deployment must use a storage
  approach that preserves application data across restarts and redeployments**.
  The exact Azure storage strategy is finalized in the infrastructure phase,
  considering cost and assignment requirements.

### Deployment (NFR-DEP)
- **DEP-1:** **One Dockerfile** is the single build artifact for both pipelines.
- **DEP-2:** Both Jenkins and GitHub Actions deploy the **same image** to the
  **same Azure target**.
- **DEP-3:** Deployment **auto-triggered** on push/merge to `main`.
- **DEP-4:** Each deployment is **verified** (public URL / `/health`) before
  being considered successful.
- **DEP-5 (refined):** Both pipelines **tag Docker images with the Git commit
  SHA** in addition to `latest` where appropriate, so exact deployed versions
  are identifiable and rollback/recovery uses a previous known-good image.

---

## 5. System Architecture (APPROVED — Task 1.4 ✅)

### 5.1 Application architecture
A classic 3-layer web application. The app is intentionally small.

```mermaid
flowchart TD
    B["User's browser<br/>Bootstrap UI (HTML/CSS/JS)"] --> F["Flask application (Python)<br/>Auth · Dashboard · Contacts · Leads<br/>Pipeline · Activities · /health"]
    F --> O["SQLAlchemy ORM"]
    O --> D["Database<br/>SQLite (dev) → Azure persistent storage"]
```

- Browser sends HTTP requests; Flask renders server-side HTML (Bootstrap) back.
- Flask uses SQLAlchemy (no raw SQL), so the DB backend is swappable via an
  environment variable (supports PORT-1 / PORT-3).
- `/health` is a tiny route returning HTTP 200, used by pipelines and Azure
  (REL-1, DEP-4).

### 5.2 DevOps / deployment architecture
The automated path from a commit to a live Azure URL, through two independent
pipelines.

```mermaid
flowchart TD
    Dev["Developer<br/>(VS Code, GitHub Desktop)"] --> GH["GitHub repository<br/>push / merge to main"]
    GH --> JK["Jenkins CI/CD<br/>test → build → push → deploy"]
    GH --> GA["GitHub Actions<br/>test → build → push → deploy"]
    JK --> DH["Docker Hub<br/>image: latest + git-sha"]
    GA --> DH
    DH --> AZ["Azure App Service for Containers<br/>runs the container"]
    AZ --> V["Verify<br/>/health → HTTP 200"]
    V -. "rollback: redeploy previous git-sha" .-> DH
```

- Push/merge to `main` triggers **both** pipelines (Jenkins via webhook, GitHub
  Actions via workflow trigger).
  *(2026-12-14: this conflicts with the later Jenkins decision to use Poll SCM
  with no webhook. It is listed, unresolved, in §13.)*
- Each pipeline runs the same 4 logical stages: **test** (quality gate, REL-2) →
  **build** (one shared Dockerfile, DEP-1) → **push** (Docker Hub) → **deploy**
  (Azure).
- Both push the same image tagged `latest` + `git-sha` (DEP-5) to the **same**
  Docker Hub repo, and deploy to the **same** Azure App Service (DEP-2).
- Each deploy verifies `/health` returns HTTP 200 (DEP-4). Rollback = redeploy a
  previous known-good `git-sha` image.

### 5.3 Deployment coordination (consideration)
Both pipelines must independently satisfy the assignment and deploy to the same
Azure target. To avoid Jenkins and GitHub Actions deploying **simultaneously**
and interfering, we will use a **simple** coordination approach (to be finalized
in the CI/CD phase) — e.g. only one pipeline auto-deploys to Azure on `main`
while the other deploys on a manual/tag trigger, or a lightweight deploy lock.
**No complex synchronization or extra infrastructure.**

### 5.4 Azure implementation considerations
1. **Container port:** the app's exposed container port must match Azure App
   Service requirements (App Service expects the app on the port given by the
   `PORT`/`WEBSITES_PORT` setting).
2. **Health endpoint:** `/health` must be configured for deployment verification
   and for Azure availability monitoring.
3. **SQLite persistence:** if SQLite is used on Azure, its file must live on
   persistent storage so data survives restarts/redeploys (D-6; strategy chosen
   in the infra phase).
4. **Single instance:** start with **one** application instance to avoid SQLite
   concurrency issues.
5. **Cost first:** verify Azure pricing and student/free-tier eligibility
   **before** provisioning any resource.

### 5.5 Host decision
**Azure App Service for Containers** (not a VM): point it at a Docker image;
public URL, HTTPS, and Azure Monitor come built in; lower cost/maintenance risk
for a student project while satisfying every requirement.

---

## 6. Database Schema (APPROVED — Task 1.5 ✅)

Five tables only. Statuses / stages / activity types are stored as plain text and
validated in the app (no lookup tables).

```mermaid
erDiagram
  CONTACTS ||--o{ DEALS : "owns (deal requires a contact)"
  CONTACTS |o--o{ ACTIVITIES : "linked to (optional)"
  LEADS |o--o| CONTACTS : "converts to"
  USERS {
    int id PK
    string email "unique, not null"
    string password_hash "not null"
    string name
    datetime created_at
  }
  CONTACTS {
    int id PK
    string name "not null"
    string email
    string phone
    string company
    text notes
    datetime created_at
  }
  LEADS {
    int id PK
    string name "not null"
    string email
    string phone
    string company
    string source
    string priority "default Medium"
    string status "default New"
    text notes
    int converted_contact_id FK "nullable"
    datetime created_at
    datetime updated_at
  }
  DEALS {
    int id PK
    string title "not null"
    decimal value ">= 0"
    string stage "default New"
    int contact_id FK "NOT NULL"
    datetime created_at
  }
  ACTIVITIES {
    int id PK
    string type "not null"
    string title
    date due_date
    string status "default Pending"
    int contact_id FK "nullable"
    datetime created_at
  }
```

### Entities
- **USERS** — seeded authentication account; password stored **hashed** (SEC-1).
  Standalone in the MVP.
- **CONTACTS** — central customer records; most relationships point here.
- **LEADS** — potential customers with full contact-like fields so conversion can
  copy name/email/phone/company/notes into a new CONTACT. `converted_contact_id`
  records the conversion and **prevents accidental duplicate conversion**
  (FR-L3).
- **DEALS** — sales opportunities; `stage` editable via the deal form
  (New → Qualified → Proposal → Won / Lost). **Every deal requires a contact**
  (`contact_id` NOT NULL).
- **ACTIVITIES** — calls, meetings, tasks, notes; `contact_id` is **optional**.

### Relationships & referential integrity
- **CONTACTS → DEALS** (1-to-many, mandatory): each deal belongs to exactly one
  contact. Deleting a contact that **has deals is blocked** (`ON DELETE RESTRICT`)
  and the app shows a clear message — preserves CRM integrity.
- **CONTACTS → ACTIVITIES** (1-to-many, optional): deleting a contact **sets the
  activity's `contact_id` to NULL** (`ON DELETE SET NULL`) — the activity record
  is preserved.
- **LEADS → CONTACTS** (zero-or-one): a lead optionally converts into one contact.
- **USERS**: standalone (auth only).

### Constraints summary
| Table | Keys | Rules / defaults |
|---|---|---|
| USERS | PK `id` | `email` unique + not null; `password_hash` not null |
| CONTACTS | PK `id` | `name` not null |
| LEADS | PK `id`; FK `converted_contact_id`→CONTACTS (nullable) | `priority` default Medium; `status` default New |
| DEALS | PK `id`; FK `contact_id`→CONTACTS (**NOT NULL**, RESTRICT) | `stage` default New; `value` ≥ 0 |
| ACTIVITIES | PK `id`; FK `contact_id`→CONTACTS (nullable, SET NULL) | `type` not null; `status` default Pending |

### Implementation status
**Implemented** in `app/models.py` (initial migration `62e63e98cc14`, applied
locally) with refinements D-17–D-20 above: `contacts.updated_at` added,
`leads.status`/`leads.priority` value lists pinned via `CheckConstraint`,
`leads.converted_contact_id` uses `ON DELETE RESTRICT`, and SQLite foreign-key
enforcement is explicitly turned on in `app/__init__.py`. `deals.stage`,
`activities.type`, and `activities.status` are also enforced via
`CheckConstraint` rather than left to application code alone. Verified
locally: both RESTRICT rules correctly block deletion, SET NULL correctly
preserves the activity while clearing its link, and both CheckConstraints
correctly reject invalid values.

---

## 7. CI/CD Pipeline Design (APPROVED — Task 1.6 ✅)

### 7.1 Trigger model (prevents simultaneous deploys)
| Pipeline | Trigger | What runs |
|---|---|---|
| GitHub Actions | Pull request | CI validation only (stages 1–3: checkout, deps, tests) |
| GitHub Actions | Release tag `v*.*.*` (e.g. `v1.0.0`) | Full pipeline incl. deploy (stages 1–8) |
| Jenkins | Push / merge to `main` | Full pipeline incl. deploy (stages 1–8) |

Both pipelines remain **independently** capable of the complete CI/CD process and
deploy the **same app** to the **same Azure target**. Simple coordination only —
no orchestration.

> **2026-12-14 note.** This table is the original Task 1.6 design. What has
> since been implemented, or decided for Jenkins, differs in places:
> - Jenkins uses Poll SCM, not a webhook, and deploys only with manual approval
>   (`JENKINS_IMPLEMENTATION_PLAN.md` Q2, Q5).
> - GitHub Actions also publishes on push to `main`.
>
> These are listed in §13 and are **not yet reconciled**. The table above is
> kept unchanged until they are decided.

### 7.2 Consistent pipeline stages (identical in both pipelines)
1. Checkout source code
2. Install dependencies
3. Run automated tests
4. Build Docker image
5. Tag image with Git commit SHA
6. Push image to Docker Hub (`latest` + `git-sha`)
7. Deploy image to Azure App Service
8. Run database migrations (`flask db upgrade`) *(added Task 2.x — Flask-Migrate, D-15)*
9. Verify deployment via `/health` (HTTP 200)

**A failed test (stage 3) blocks all later publish/deploy stages.** Running
`flask db upgrade` twice (once per pipeline) is safe — Alembic tracks the
current schema version in the database and the step is a no-op if nothing
changed.

```mermaid
flowchart TD
    T["Trigger: push / merge to main<br/>(GitHub webhook)"] --> S1[1 - Checkout source code]
    S1 --> S2[2 - Install dependencies]
    S2 --> S3[3 - Run automated tests]
    S3 --> S4[4 - Build Docker image]
    S4 --> S5[5 - Tag image with Git SHA]
    S5 --> S6[6 - Push image to Docker Hub]
    S6 --> S7[7 - Deploy image to Azure]
    S7 --> S8[8 - Run flask db upgrade]
    S8 --> S9[9 - Verify /health → HTTP 200]
    S3 -. "test fails → stop, no publish/deploy" .-> X[Pipeline fails]
```
*Jenkins pipeline (defined in `Jenkinsfile`).*

```mermaid
flowchart TD
    PR["Trigger A: pull request<br/>→ CI validation only (1–3)"] --> G1[1 - Checkout source code]
    TAG["Trigger B: release tag v*.*.*<br/>→ full pipeline (1–9)"] --> G1
    G1 --> G2[2 - Install dependencies]
    G2 --> G3[3 - Run automated tests]
    G3 --> G4[4 - Build Docker image]
    G4 --> G5[5 - Tag image with Git SHA]
    G5 --> G6[6 - Push image to Docker Hub]
    G6 --> G7[7 - Deploy image to Azure - OIDC auth]
    G7 --> G8[8 - Run flask db upgrade]
    G8 --> G9[9 - Verify /health → HTTP 200]
```
*GitHub Actions pipeline (defined in `.github/workflows/`).*

### 7.3 Jenkins webhook security
Jenkins runs locally in Docker Desktop, so GitHub must reach it to trigger builds
**without exposing the admin dashboard publicly**. Planned approach (finalized in
implementation):
- Expose **only** the webhook/build-trigger endpoint via a secure tunnel
  (e.g. Cloudflare Tunnel or ngrok) — not the Jenkins admin UI; or
- Fall back to Jenkins **polling** GitHub if a tunnel is impractical.
- Protect the webhook with a shared **secret**; keep the Jenkins admin behind
  authentication, never public.

> **2026-12-14 note.** The Jenkins plan (decision Q2, approved 2026-12-12) chose
> **Poll SCM every 5 minutes, with no webhook, relay or tunnel**. Jenkins is
> reachable only on `127.0.0.1:8080`. No webhook secret exists in Jenkins: the
> only stored credential is `dockerhub-jenkins`. See §13 (item A/B).

### 7.4 Secrets & credentials required (documented, never committed)
| Pipeline | Stored in | Required secrets |
|---|---|---|
| Jenkins | Jenkins Credentials | Docker Hub username + access token; Azure auth (service principal / OIDC); webhook secret |
| GitHub Actions | GitHub Secrets / Variables | Docker Hub username + access token; Azure OIDC IDs (client / tenant / subscription) — **no stored Azure password** |

`.env` is gitignored; `.env.example` documents variable **names only**.

### 7.5 Rollback / recovery procedure (both pipelines)
1. Identify the previous **known-good Git SHA** image in Docker Hub.
2. Redeploy that exact image tag to Azure App Service.
3. Verify via `/health` (HTTP 200).
4. Confirm the recovered application version is live.

### 7.6 Assignment requirement mapping
| Mandatory requirement | Met by |
|---|---|
| Jenkins pipeline + Jenkinsfile | §7.2 Jenkins diagram; `Jenkinsfile` |
| GitHub Actions workflow YAML | §7.2 GHA diagram; `.github/workflows/` |
| GitHub webhook / automatic triggers | §7.1 (webhook + push + release tag) |
| Automated testing + failure demo | Stage 3 blocks pipeline on failure |
| Docker build, SHA tagging, Docker Hub publish | Stages 4–6 |
| Azure deployment | Stage 7 |
| Deployment verification | Stage 8 (`/health`) |
| Recovery / rollback | §7.5 |
| Two independent pipelines | Jenkins + GitHub Actions, both full CI/CD |

---

## 8. Project Folder Structure & Dev Environment (APPROVED — Task 1.7 ✅)

### 8.1 Folder structure
Local root: `Documents\ClientFlow-CRM` (this becomes the GitHub repo). Files are
created in the environment-setup phase — keep Blueprints separate (do **not**
collapse into one routes file).

```
clientflow-crm/
├── app/
│   ├── __init__.py          app factory (builds & configures Flask)
│   ├── models.py            SQLAlchemy models (5 tables)
│   ├── extensions.py        shared db / login objects
│   ├── routes/              Blueprints — one file per module
│   │   ├── auth.py
│   │   ├── dashboard.py
│   │   ├── contacts.py
│   │   ├── leads.py
│   │   ├── deals.py
│   │   └── activities.py
│   ├── templates/           Jinja2 + Bootstrap HTML
│   └── static/              CSS / JS / images
├── tests/                   pytest
│   ├── conftest.py          test setup (temp db, test client)
│   └── test_*.py            one per module
├── instance/                local SQLite db (gitignored)
├── migrations/              Flask-Migrate / Alembic (versioned schema changes, committed)
├── .github/workflows/
│   └── ci-cd.yml            GitHub Actions pipeline
├── Jenkinsfile              Jenkins pipeline (pipeline-as-code)
├── Dockerfile
├── .dockerignore
├── .gitignore
├── requirements.txt         pinned dependencies
├── config.py                env-based configuration
├── wsgi.py                  app entry point (local + container)
├── .env.example             env var NAMES only (no secrets)
├── README.md
└── PROJECT_TRACKER.md
```

### 8.2 Software — install now vs. later
- **Install now:** VS Code (+ Python extension), Python 3.12, Git, GitHub
  Desktop, GitHub account.
- **Later:** Docker Desktop (Phase 7), Docker Hub account (Phase 8), Jenkins via
  Docker (Phase 9), Azure (Phase 12 — after cost review).

### 8.3 Local project location
`C:\Users\Dell\Documents\ClientFlow-CRM`, opened and managed in VS Code.

---

## 9. Phase Roadmap

- [x] **Phase 1** — Project planning & requirements — ✅ CLOSED (all tasks approved & locked)
- [ ] **Phase 2** — UI/UX and application architecture
- [ ] **Phase 3** — Development environment setup
- [ ] **Phase 4** — Flask application development
- [ ] **Phase 5** — Database and application testing
- [ ] **Phase 6** — Git and GitHub collaboration
- [x] **Phase 7** — Docker containerization — ✅ commit `193d209` (see §9.1)
- [x] **Phase 8** — Docker Hub — ✅ `hassancontainers/clientflow-crm` (see §9.1)
- [x] **Phase 9** — Jenkins installation and configuration — ✅ J0–J4, J6 (see §9.1)
- [ ] **Phase 10** — Jenkins CI/CD pipeline — 🔶 in progress: CI + Docker Hub publish done (J5, J7); Poll SCM trigger done on `ci/jenkins` (J8); failure evidence (J9) open
- [x] **Phase 11** — GitHub Actions pipeline — ✅ CI + Docker Hub publish (PR #1); Azure deploy belongs to Phase 14
- [ ] **Phase 12** — Microsoft Azure infrastructure
- [ ] **Phase 13** — Deployment through Jenkins
- [ ] **Phase 14** — Deployment through GitHub Actions
- [ ] **Phase 15** — Failure testing and recovery
- [ ] **Phase 16** — Monitoring and maintenance
- [ ] **Phase 17** — Documentation and architecture diagrams
- [ ] **Phase 18** — Final demonstration and viva preparation

### Phase 1 task checklist
- [x] Task 1.1 — Finalize project scope
- [x] Task 1.2 — Define functional requirements
- [x] Task 1.3 — Define non-functional requirements
- [x] Task 1.4 — System architecture
- [x] Task 1.5 — Plan the database entities
- [x] Task 1.6 — DevOps deployment / CI-CD pipeline design
- [x] Task 1.7 — Project folder structure & dev environment planning

**Phase 1 — Planning: CLOSED.** Scope, requirements, architecture, DB schema,
pipeline design, and folder structure are locked. **Next:** environment setup —
Task 2.1 (Software Installation & Verification).

> Note: "Identify the CRM modules" is already complete — the 5 modules are
> defined in the locked scope (§2) and functional requirements (§3).

> Note (2026-12-14): the checkboxes for Phases 2–6 were **not reconciled** in
> this DevOps/CI-CD sync. The Git history shows the application milestones were
> committed (auth, Contacts, Leads, Deals, Activities, Dashboard, UI). Phase 6
> (team collaboration) has not been verified. Phases 12–18 are not started.

### 9.1 DevOps / CI-CD progress (verified 2026-12-14)

All items below were checked against the Git repository, the running Jenkins
controller (read-only), Docker Hub (anonymous, read-only) and the evidence in
`D:\CRM\evidence\`. Jenkins details are in `JENKINS_IMPLEMENTATION_PLAN.md`.

| Area | Status | Verified evidence |
|---|---|---|
| Docker image + Compose (PostgreSQL 17) | ✅ Done | Commit `193d209`: `Dockerfile`, `.dockerignore`, `compose.yaml` |
| GitHub Actions pipeline | ✅ CI + publish | `.github/workflows/ci-cd.yml`: test → build + smoke → publish. Triggers: PR to `main` (no publish), push to `main`, `v*.*.*` tags, manual run. Merged in PR #1 (`93a36c0`). Runs: PR run on `4f7829e` and push run on `93a36c0`, both success |
| GitHub Actions Docker Hub tags | ✅ | `latest` and `93a36c0152fa32b4130d5f096e88caf93ba71456` → `sha256:7ff75170…0e6e24`. Also the older manual tag `193d2099…` |
| Jenkins controller (J1–J3) | ✅ Done | `clientflow-jenkins:2.580.3-2` (Jenkins 2.580.3, JDK 21), `127.0.0.1:8080` only, uid 1000, 1 executor, security on, container healthy |
| Jenkins credentials (J4, J6) | ✅ Done | One credential, ID `dockerhub-jenkins` (Global). Secret values never inspected |
| Jenkins CI pipeline (J5) | ✅ Done | Commit `acd1dd5`; `Jenkinsfile` stages Checkout → Preflight → Test → Build image → Smoke test; build #1 SUCCESS, 171 tests |
| Jenkins Docker Hub publishing (J7) | ✅ Done | Commit `6a33e85`. Build #2 → `jenkins-2-6a33e85`, build #3 → `jenkins-3-6a33e85`. `jenkins-latest` = build #3's digest. GitHub Actions tags unchanged. Acceptance test 3: Publish skipped on a branch that may not publish, Docker Hub unchanged |
| J7 cleanup | ✅ Done | Temporary Jenkins job, and the remote and local `ci/jenkins-no-publish-test` branches, deleted 2026-12-14. Original job config and builds #1–#3 preserved |
| Jenkins automatic trigger (J8) | ✅ Done (Poll SCM, on `ci/jenkins`) | Poll SCM `H/5 * * * *` set in the job page (config sha256 `9040d0cc…5be83`). The push of `1335a77` (09:16:30 UTC) started build #4 at 09:18:44 UTC (**2 min 14 s**), cause `SCMTriggerCause`.<br>Build #4 passed: 171 tests and the smoke test. It published `jenkins-4-1335a77` + `jenkins-latest` → `sha256:eec2a10a…cb5ec`, verified on Docker Hub; GitHub Actions tags unchanged.<br>Exactly one build; later polls "No changes"; builds #1–#4 all SUCCESS.<br>Evidence: `D:\CRM\evidence\j8-summary.md` + `j8-SHA256SUMS.txt`. **This is polling, not a webhook** (see §13 A/B) |
| Jenkins failure/recovery evidence (J9) | ⏳ Not started | — |
| Azure infrastructure and deployment (both pipelines) | ⏳ Not started | Blocked by the decisions in §13 |
| Monitoring, failure recovery on Azure, final submission | ⏳ Not started | — |

**Git state (2026-12-14):**
- Branches: `main` = `93a36c0`, `ci/github-actions` = `4f7829e`, `ci/jenkins` = `1335a77` (the J0–J7 docs sync commit, pushed during J8). Local and `origin` match.
- `ci/jenkins` (J1–J8) is **not yet merged** into `main`.
- `/health` exists, and both pipelines' smoke tests check it.

---

## 10. Decisions Log

| # | Decision | Rationale | Date |
|---|----------|-----------|------|
| D-1 | App kept intentionally modest; effort goes to DevOps | Rubric: complexity is not graded | 2026-11-30 |
| D-2 | Simple seeded login (Option A) | "Not fully public" without eating time | 2026-11-30 |
| D-3 | 5 modules + auth, scope frozen | Keep the project manageable | 2026-11-30 |
| D-4 | FR-T4 (activity↔contact) promoted to MVP | Low cost, high value for demo | 2026-11-30 |
| D-5 | Tag Docker images with Git commit SHA + `latest` | Exact version ID + reliable rollback/recovery | 2026-11-30 |
| D-6 | DB is env-based: SQLite local, persistent storage on Azure (strategy TBD) | Preserve data across restarts/redeploys; decide cost in infra phase | 2026-11-30 |
| D-7 | Host on Azure App Service for Containers (not a VM) | Built-in URL/HTTPS/monitoring; lower cost & maintenance | 2026-11-30 |
| D-8 | Deployment coordination kept simple; decided in CI/CD phase | Avoid simultaneous Jenkins/GHA deploys without heavy orchestration | 2026-11-30 |
| D-9 | Single app instance on Azure (at least initially) | Avoid SQLite concurrency issues | 2026-11-30 |
| D-10 | DEALS.contact_id NOT NULL; block contact delete when deals exist (RESTRICT) | Protect CRM integrity; clear user message | 2026-11-30 |
| D-11 | LEADS carry full contact-like fields (email/phone/company/notes) | Clean lead→contact conversion | 2026-11-30 |
| D-12 | Triggers: Jenkins deploys on push to `main`; GHA validates on PR, deploys on release tag | Prevent simultaneous deploys without orchestration | 2026-11-30 |
| D-13 | Jenkins webhook via secure tunnel (admin UI not public); polling as fallback | Reach local Jenkins safely | 2026-11-30 |
| D-14 | Project lives at `Documents\ClientFlow-CRM`, managed in VS Code | User wants real local files on their PC | 2026-11-30 |
| D-15 | Flask-Migrate (Alembic) added now, before models exist | Clean initial migration; retrofitting after tables exist is more friction | 2026-12-01 |
| D-16 | Azure database engine stays **TBD** (SQLite-on-persistent-storage vs. PostgreSQL) | Not yet decided; defer to infra phase per cost/requirements review (see D-6, NFR PORT-3) | 2026-12-01 |
| D-17 | Added `contacts.updated_at` (not in the original Task 1.5 schema) | User's model shorthand implied it; harmless, matches Leads' pattern | 2026-12-02 |
| D-18 | `leads.status` ∈ {New, Contacted, Qualified, Lost}; `leads.priority` ∈ {Low, Medium, High} | Exact value lists were never pinned in Task 1.5; enforced via CheckConstraint | 2026-12-02 |
| D-19 | `leads.converted_contact_id` FK uses `ON DELETE RESTRICT` (not SET NULL) | Prevents a loophole: SET NULL would let a converted lead look un-converted again, allowing duplicate conversion | 2026-12-02 |
| D-20 | SQLite FK enforcement explicitly enabled via `PRAGMA foreign_keys=ON` on every connection (app/__init__.py) | SQLite ignores RESTRICT/SET NULL by default unless this is set; found during models design review | 2026-12-02 |

---

## 11. Final Submission Checklist (from official rubric)

- [ ] GitHub repository URL
- [ ] Docker Hub image URL
- [ ] Public Azure application URL
- [ ] Dockerfile
- [ ] Jenkinsfile
- [ ] GitHub Actions workflow files
- [ ] Jenkins pipeline execution screenshots
- [ ] GitHub Actions execution screenshots
- [ ] Successful Azure deployment screenshots
- [ ] Failed pipeline execution screenshots
- [ ] System architecture diagram
- [ ] Jenkins CI/CD pipeline diagram
- [ ] GitHub Actions CI/CD pipeline diagram
- [ ] Technical project report
- [ ] Individual team member contribution details

---

## 12. Open Items

- [ ] **Team size** — how many active teammates + do they have GitHub accounts?
  (Needed before Phase 6 — GitHub collaboration.)

---

## 13. Outstanding Decisions Before Azure Deployment

Recorded 2026-12-14. These are **differences between documents, not
decisions**. None has been changed. Each needs the project owner's approval
before the Azure phase. J8 has shown that polling works technically. A/B still
needs a decision on whether polling is acceptable for the assignment.

| # | Topic | `JENKINS_IMPLEMENTATION_PLAN.md` (approved 2026-12-12) | This tracker (Task 1.6, 2026-11-30) | Decision needed |
|---|---|---|---|---|
| A / B | Jenkins trigger | **Poll SCM every 5 minutes** (`H/5 * * * *`). No webhook, relay or tunnel; Jenkins stays on `127.0.0.1` (Q2) | Jenkins triggered by a **GitHub webhook** on push to `main`, via a secure tunnel, with polling only as a fallback (§5.2, §7.1, §7.3, §7.4 "webhook secret", D-12, D-13) | Confirm polling as the final approach, then update §5.2/§7 and D-12/D-13. Also confirm that polling satisfies the rubric item "GitHub webhook / automatic triggers" (§7.6). *Status 2026-12-14: Poll SCM is implemented and verified (J8, on `ci/jenkins`). No webhook exists. This decision is **still open**: J8 does not show that polling meets a webhook requirement.* |
| C / D | Who deploys to Azure, and how | Jenkins deploys **only with a manual `input` approval**. The automatic strategy is decided in the Azure phase (Q5, §10) | **Both pipelines independently** support full deployment to the same target. Jenkins deploys on push to `main`; GitHub Actions deploys on release tags (§7.1, DEP-2, DEP-3, D-8, D-12) | Choose the deploy trigger for each pipeline. Keep a single automatic deployer, to avoid races |
| E | Azure database | Not decided ("Azure Database for PostgreSQL is likely; not SQLite", §10) | **TBD**: SQLite on persistent storage vs PostgreSQL (D-6, D-16, PORT-3, §5.4) | Evaluate cost (student/free tier) and technical fit, then decide |

**Related observations (also not resolved):**
- GitHub Actions already **publishes on push to `main`**, not only on release
  tags (`.github/workflows/ci-cd.yml`; see `CI_CD_GUIDE.md`). This differs from
  §7.1, where a pull request runs CI only and a release tag runs the full pipeline.
- Jenkins tags its images `jenkins-<build>-<sha7>` and `jenkins-latest`
  (Q3/Q4, approved), not `latest` + the full SHA (§5.2, §7.2, DEP-5). The plan
  says `jenkins-latest` is never used for deployment. Deploys use immutable tags.
- The Jenkins job builds `ci/jenkins`. Switching it to `main` waits for
  `ci/jenkins` to be merged.
