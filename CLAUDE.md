# CLAUDE.md — ClientFlow CRM

## 1. Project Overview

Project: ClientFlow CRM
Type: Flask-based Customer Relationship Management web application
Academic context: Cloud Computing / DevOps assignment
Assignment title: End-to-End Web Application Deployment Using DevOps and Microsoft Azure
Repository: https://github.com/hassanmehmood56/clientflow-crm.git

ClientFlow CRM is a lightweight CRM application for managing contacts, leads, deals, and activities. It is also the application used to demonstrate an end-to-end DevOps workflow involving GitHub, Docker, Jenkins, GitHub Actions, and Microsoft Azure.

### Primary objectives

1. Build a reliable and functional CRM application.
2. Maintain clean, modular, maintainable code.
3. Implement automated testing and database migrations.
4. Demonstrate collaborative Git/GitHub workflows.
5. Build Docker images and publish them to Docker Hub.
6. Configure Jenkins and GitHub Actions CI/CD pipelines.
7. Deploy the application to Azure.
8. Demonstrate monitoring, failure recovery, and rollback.
9. Produce technical documentation, diagrams, and screenshots.

## 2. Development Environment

The confirmed development environment is:

- Operating system: Windows
- Local project directory: `C:\Users\Dell\Documents\ClientFlow-CRM`
- Python: 3.12.10
- Git: 2.54.0.windows.1
- Editor: Visual Studio Code
- Git interface: GitHub Desktop
- Virtual environment: `.venv`
- GitHub repository: `hassanmehmood56/clientflow-crm`
- Primary AI coding assistant: Claude Desktop

Do not assume the current machine, installed tools, Git state, or environment configuration has remained unchanged. Verify before performing environment-dependent operations.

## 3. Technology Stack

### Application

- Python
- Flask
- Flask-SQLAlchemy
- SQLAlchemy
- Flask-WTF / WTForms
- Flask-Login
- Jinja2
- Bootstrap
- SQLite for local development and testing
- PostgreSQL-compatible database design

### DevOps

- Git and GitHub
- GitHub Issues, branches, pull requests, reviews, and project tracking
- Docker
- Docker Hub
- Jenkins
- GitHub Actions
- Microsoft Azure App Service for Containers
- Flask-Migrate / Alembic for database migrations

Do not introduce new dependencies or frameworks without explaining why they are necessary and obtaining approval.

## 4. Application Architecture

Use a modular Flask application with:

- Application factory pattern
- Flask Blueprints
- SQLAlchemy models
- WTForms
- Jinja2 templates
- Authentication-protected routes
- Centralized configuration
- Automated tests

### Request flow

Browser → Flask application → Routes / Blueprints → SQLAlchemy → Database

### Required endpoints

- `/` — Dashboard
- `/health` — Health-check endpoint

`/health` supports deployment verification and monitoring and is **required for the DevOps phase**, but it is implemented later, as its own small DevOps-readiness step **after** the CRM core milestones (M3–M6) are complete — not added during the current application milestones. Do not add it now.

### Project organization

Preserve the existing project structure. The actual application entry point is `wsgi.py` (not `run.py`). Do not rename either file. A representative structure is:

```
ClientFlow-CRM/
├── app/
│   ├── __init__.py
│   ├── models.py
│   ├── forms.py
│   ├── routes/
│   │   ├── auth.py
│   │   ├── contacts.py
│   │   ├── leads.py
│   │   ├── deals.py
│   │   └── activities.py
│   ├── templates/
│   │   ├── base.html
│   │   ├── main/            (dashboard lives here — see note below)
│   │   ├── auth/
│   │   ├── contacts/
│   │   ├── leads/
│   │   ├── deals/
│   │   └── activities/
│   └── static/
├── migrations/
├── tests/
├── config.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .gitignore
├── .env.example
├── wsgi.py
└── CLAUDE.md
```

The Dashboard follows the same per-module subfolder convention already used by every other module (`auth/`, `contacts/`) — i.e. `app/templates/main/` — rather than a flat `dashboard.html` at the top level of `templates/`.

This is a structural reference, not permission to create missing files prematurely. Inspect the actual repository before making changes.

## 5. Approved Application Scope

The MVP contains five main functional areas.

### 5.1 Authentication

- Login
- Logout
- Password hashing
- Protected application routes
- Seeded initial login account
- Session management
- CSRF protection

Logout must use POST, not GET.

### 5.2 Contacts

- List contacts
- Create contacts
- Edit contacts
- Delete contacts safely
- Search by contact name or company
- Display linked deals and activities

Deletion rules:

- A contact linked to a deal cannot be deleted.
- A contact referenced by a converted lead cannot be deleted.
- A contact linked only to activities may be deleted.
- Activities must remain in the database when their contact is deleted, with `contact_id` set to NULL.
- Display understandable error messages when deletion is blocked.

### 5.3 Leads

- List leads
- Create leads
- Edit leads
- Delete leads
- Search and filter
- Manage lead status and priority
- Convert a lead into a contact

Conversion must not create duplicate contacts. A lead already converted must not be converted again.

### 5.4 Deals

- Create, list, edit, and delete deals
- Link every deal to a required contact
- Validate that deal value is nonnegative
- Manage deal stages

Approved stages:
`New → Qualified → Proposal → Won / Lost`

A contact associated with a deal cannot be deleted.

### 5.5 Activities

- Create, list, edit, and delete activities
- Support calls, meetings, tasks, and notes
- Optional contact association
- Due dates
- Pending and Complete statuses
- Display overdue and upcoming activities separately

**Activity titles must become required in Milestone 5.** The database schema currently has `activities.title` as nullable (it was never part of an approved requirement until now). Before implementing this in M5: review the existing `activities` table and current data, confirm whether a migration step is needed to enforce `NOT NULL` safely (e.g. backfilling any existing NULL titles first), and report the migration implications before changing the column. Do not treat this as already implemented.

### 5.6 Dashboard

The dashboard should show:

- Total contacts
- Total leads
- Total deals
- Active deals
- Open pipeline value
- Won deal value
- Recent leads
- Recent deals
- Recent activities
- Overdue activities
- Upcoming activities

Active deals include New, Qualified, and Proposal stages. Total deals is the count of all deals regardless of stage, shown alongside active deals, open pipeline value, and won deal value.

Provide appropriate empty states when there is no data.

## 6. Approved Database Design

The application uses five main tables:

1. `users`
2. `contacts`
3. `leads`
4. `deals`
5. `activities`

Do not change the approved schema or relationships without explaining the impact and obtaining approval.

### USERS

- `id` — Primary key
- `email` — Unique, not null
- `password_hash` — Not null
- `name` — Nullable
- `created_at`

### CONTACTS

- `id`
- `name` — Required
- `email`
- `phone`
- `company`
- `notes`
- `created_at`
- `updated_at`

### LEADS

- `id`
- `name` — Required
- `email`
- `phone`
- `company`
- `source`
- `priority` — Default Medium
- `status` — Default New
- `notes`
- `converted_contact_id` — Nullable foreign key to Contacts
- `created_at`
- `updated_at`

Approved lead statuses:

- New
- Contacted
- Qualified
- Lost

Approved priorities:

- Low
- Medium
- High

### DEALS

- `id`
- `title`
- `value` — Must be greater than or equal to zero
- `stage` — Default New
- `contact_id` — Required foreign key to Contacts
- `created_at`

Approved stages:

- New
- Qualified
- Proposal
- Won
- Lost

### ACTIVITIES

- `id`
- `type` — Call, Meeting, Task, or Note
- `title` — Required (see §5.5 — not yet enforced at the database level; becomes required in M5)
- `due_date`
- `status` — Default Pending
- `contact_id` — Nullable foreign key to Contacts
- `created_at`

Approved activity statuses:

- Pending
- Complete

### Important relationship rules

- A deal requires a contact.
- A contact with linked deals cannot be deleted.
- A contact referenced by `leads.converted_contact_id` cannot be deleted.
- Deleting a contact must preserve its activities by setting their `contact_id` to NULL.
- The converted lead relationship must use restrictive deletion behavior.
- Normalize email addresses to lowercase in application logic.
- Strip whitespace from submitted text.
- Convert blank optional fields to `None`.

Preserve SQLite and PostgreSQL compatibility.
Database constraints and indexes should remain consistent with the approved model design.

## 7. Development Rules

Follow these rules for every implementation task.

### Before changing code

1. Inspect the current Git branch and working tree.
2. Inspect relevant source files.
3. Read existing models, forms, routes, templates, and tests.
4. Understand existing conventions.
5. Identify possible effects on other modules.
6. Explain the implementation plan before starting substantial changes.

Never overwrite existing implementation simply because another approach seems cleaner.

### During implementation

- Follow the existing architecture.
- Keep routes modular.
- Reuse existing forms and shared templates.
- Avoid duplicated business logic.
- Use appropriate validation.
- Protect routes with authentication.
- Use POST for mutating operations.
- Preserve CSRF protection.
- Handle database errors safely.
- Call `db.session.rollback()` after an `IntegrityError` before performing further database operations.
- Use friendly error messages.
- Keep changes limited to the current milestone.
- Do not add unrelated features or dependencies.

### Frontend rules

- Use the existing Bootstrap-based design.
- Reuse the shared navigation and base template.
- Keep forms consistent.
- Provide success and error feedback.
- Provide loading or empty states where appropriate.
- Maintain responsive behavior.
- Avoid unnecessary redesigns during backend-focused milestones.

### Security rules

- Never hardcode secrets.
- Never commit `.env` or database files.
- Use password hashing.
- Keep authentication protection in place.
- Preserve CSRF protection.
- Validate user input on the server.
- Use parameterized ORM/database operations.
- Store deployment secrets in GitHub Secrets or Jenkins Credentials.
- Do not expose credentials in logs, screenshots, or reports.

## 8. Testing and Verification

Testing is mandatory before declaring a milestone complete.
Use the existing test framework and fixtures.

For each milestone:

1. Add tests for new functionality.
2. Test successful operations.
3. Test invalid inputs.
4. Test authentication protection.
5. Test relevant database relationships.
6. Test deletion and failure cases.
7. Run the full test suite.
8. Check migration consistency.
9. Review the Git diff.
10. Report the exact results.

Important verification commands include:

```
pytest -v
flask db check
git status --short
git diff --check
git diff
```

Use the project's configured Flask environment when running Flask commands.

Never claim that tests passed unless they were actually executed and their results were observed.
Never use the real development database for scratch tests or destructive experiments. Use the test database and isolated test fixtures.
Do not delete user data to make tests pass.

## 9. Git and Collaboration Workflow

The Git workflow is controlled by the user.

### General rules

- Work on the existing repository.
- Use meaningful commits.
- Keep changes focused.
- Do not amend or rewrite existing commits without approval.
- Do not force-push.
- Do not push automatically.
- Do not commit automatically.
- Never stage unrelated files.
- Never include `.env`, `.venv`, SQLite databases, caches, or generated temporary files.

### Mandatory milestone workflow

Every milestone follows this sequence:

**Step 1 — Plan**
Inspect the repository and present:

- Scope
- Files expected to change
- Implementation approach
- Database impact
- Tests required
- Risks and dependencies

Wait for user approval.

**Step 2 — Implement**
Implement only the approved scope.

**Step 3 — Verify**
Run the tests and checks. Inspect all changed files.

**Step 4 — Report**
Provide:

- Summary of changes
- Exact files changed
- Test results
- Migration status
- Git status
- Any known limitations

**Step 5 — Wait for review**
The user will bring the implementation report to ChatGPT for independent review.
Do not commit before explicit user authorization.

**Step 6 — Commit**
Only after approval:

1. Confirm the staging area is empty.
2. Stage only the reviewed files.
3. Show the exact staged file list.
4. Verify no unrelated files are staged.
5. Commit with the approved message.
6. Report commit hash and final Git status.

Do not push.

**Step 7 — Push**
The user reviews the commit and pushes through GitHub Desktop after approval.
Never perform a push without explicit authorization.

## 10. Current Project Progress

The following is the last confirmed project state. Always verify it against the actual repository before acting.

### Milestone 1 — Shared Scaffolding

Status: **Committed and pushed**

Commit: `a88740c23027a9e18ffc50ecaa4eb645ba13e3e8`
Commit message: `Add shared CRM navigation and test scaffolding`

Completed:

- Shared navigation
- Dashboard navigation link
- POST logout form
- CSRF protection
- Shared choice-list constants
- Test fixtures
- Logout method verification

Verification:

- 12/12 tests passed
- No database migration drift

### Milestone 2 — Contacts Management

Status: **Committed locally — push still awaiting confirmation**

Commit hash: `7a56a084dacdec6e1a73c00c848bdd1f7080d6c5`
Commit subject: `Implement Contacts module with search and safe deletion`
The commit also contains the reported Claude co-author trailer.

Completed:

- Contact form
- Contacts blueprint
- Contact listing
- Search by name and company
- Contact creation
- Contact editing
- Safe contact deletion
- Linked deals and activities display
- Deletion protection for deals and converted leads
- Activity preservation when a contact is deleted
- Contacts navigation link
- Contact test fixtures
- Contacts tests

Verification reported:

- 28/28 tests passed
- No migration drift
- SQLite integrity check returned `ok`
- All five database tables were empty after cleanup
- Exactly eight intended files were included
- Working tree reported clean after the M2 commit

The eight files:

1. `app/__init__.py`
2. `app/forms.py`
3. `app/routes/contacts.py`
4. `app/templates/base.html`
5. `app/templates/contacts/form.html`
6. `app/templates/contacts/list.html`
7. `tests/conftest.py`
8. `tests/test_contacts.py`

Last reported Git status:

- Branch: `main`
- Ahead of `origin/main` by one commit (the M2 commit above)
- Working tree clean
- **Not yet pushed**

Important: Do not assume M2 has been pushed. Verify Git status and wait for the user to confirm the push.

## 11. Remaining Milestones

Implement one milestone at a time.

### M3 — Leads Management

- Lead CRUD
- Status and priority
- Search and filters
- Lead-to-contact conversion
- Prevent duplicate conversion
- Respect the restrictive converted-contact relationship
- Add comprehensive tests

### M4 — Deals Management

- Deal CRUD
- Deal stages
- Required contact relationship
- Nonnegative deal values
- Contact deletion restrictions
- Add comprehensive tests

### M5 — Activities Management

- Activity CRUD
- Activity types
- Due dates
- Pending and Complete statuses
- Optional contact relationship
- Preserve activities after contact deletion
- Make `activities.title` required (see §5.5): review the existing table/migration implications first, then implement and migrate
- Add comprehensive tests

### M6 — Dashboard

- Summary counts (including Total Deals, see §5.6)
- Active deals
- Open pipeline value
- Won deal value
- Recent leads and deals
- Recent activities
- Separate overdue and upcoming activities
- Empty states
- Dashboard authentication routing
- Dashboard templates live under `app/templates/main/` (see §4)

Do not begin a later milestone until the current milestone is reviewed and approved.

## 12. DevOps Implementation Plan

After the core application is implemented and verified, complete the DevOps assignment.

### GitHub collaboration

Demonstrate:

- Branch-based development
- Issues
- Pull requests
- Code reviews
- GitHub Projects
- Conflict simulation and resolution
- Meaningful commit history

Do not fabricate collaboration activity. Use genuine, documented examples.

### Docker

- Create a production-appropriate Dockerfile.
- Add `.dockerignore`.
- Build the application image.
- Run the container locally.
- Verify `/health`.
- Publish versioned images to Docker Hub.
- Use commit SHA tags where appropriate.

### DevOps readiness step (before CI/CD and deployment work)

- Implement the `/health` endpoint described in §4, once the CRM core milestones (M3–M6) are complete.

### GitHub Actions

- Run automated tests on pull requests.
- Block deployment if tests fail.
- Run the full release workflow on approved release tags.
- Build and publish Docker images.
- Deploy to Azure when configured.

### Jenkins

- Configure a Jenkins pipeline.
- Run tests.
- Build Docker images.
- Publish images to Docker Hub.
- Deploy to Azure.
- Verify application health.

Avoid simultaneous deployment races between Jenkins and GitHub Actions.

### Azure

Target deployment: Azure App Service for Containers.

Configure:

- Container image
- Required environment variables
- Database connectivity
- Health verification
- Deployment secrets
- Rollback procedure

The production database strategy is still to be finalized. Do not assume SQLite is appropriate for production.

### Database migrations

Run:

```
flask db upgrade
```

as a controlled deployment migration step before application health verification.

Plan migrations carefully. Rolling back an application image does not automatically reverse an incompatible database migration.

### Failure and recovery demonstrations

Include documented examples of:

- Failed tests blocking deployment
- Failed image build
- Deployment failure
- Health-check failure
- Recovery to a known-good image
- Rollback verification

Do not introduce destructive failures into production.

## 13. Documentation and Deliverables

The assignment requires:

- Architecture diagram
- Application workflow diagram
- Database ER diagram
- Git/GitHub workflow evidence
- Docker workflow evidence
- Jenkins pipeline evidence
- GitHub Actions evidence
- Azure deployment evidence
- Monitoring and health-check evidence
- Failure and recovery evidence
- Screenshots
- Technical report
- Team contribution documentation
- Final demonstration

Keep screenshots and documentation consistent with the actual implementation. Never invent successful deployments, test results, or pipeline runs.

## 14. Communication and Working Style

The user prefers:

- One milestone at a time
- Clear, beginner-friendly explanations
- GUI-first guidance where practical
- Exact commands when terminal work is needed
- Explicit Claude implementation prompts
- Independent technical review
- No assumptions about the local machine or Git state
- Approval before commits and pushes

When working with the user:

1. Explain what needs to happen.
2. Give the exact next action.
3. Wait for confirmation when the step requires user interaction.
4. Do not overwhelm the user with future steps.
5. Clearly distinguish verified facts from assumptions.
6. Report errors honestly.
7. Never say an operation succeeded unless it was verified.

When asked to implement a milestone, first inspect the repository and provide a plan. Do not immediately start editing.

## 15. Most Important Rules

1. Preserve the approved application scope and database relationships.
2. Inspect before editing.
3. Do not modify unrelated files.
4. Do not introduce unnecessary dependencies.
5. Do not use the real development database for scratch testing.
6. Run and report actual tests.
7. Verify migrations after database-related work.
8. Never commit or push without explicit user approval.
9. Never stage unrelated files or secrets.
10. Complete and review each milestone before moving to the next.
11. Treat this document as project guidance, but treat the actual repository as the source of truth for current implementation and Git state.
12. If instructions conflict or a significant design change is needed, stop and ask the user before proceeding.

**Current next action:** Verify the M2 push status. Once the user confirms the push, prepare the M3 Leads Management plan and wait for approval before implementation.
