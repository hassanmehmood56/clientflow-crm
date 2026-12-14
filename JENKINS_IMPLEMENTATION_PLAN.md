# Jenkins Implementation Plan: ClientFlow CRM

**Status:** APPROVED. Branch `ci/jenkins`: **J0–J8 done** (J1–J5 committed as `acd1dd5`; J7 committed as `6a33e85` and pushed). J7 acceptance tests 1–3 passed, and the temporary test job and branch were removed on 2026-12-14. J8: Poll SCM `H/5 * * * *` was set in the job page, and build #4 was started by an SCM change on 2026-12-14. **Next: J9 (failure, recovery and evidence), not started.** Per-phase results are in §12. J5 details and refinements R1–R12 are in `JENKINS_J5_PLAN.md`. The J7 design and results are in §12 J7.
**Date:** 2026-12-12 (documentation synchronized with the repository, Jenkins and Docker Hub on 2026-12-14)
**Scope:** University semester project (Cloud Computing / DevOps), Jenkins milestone.

## Milestone status (verified 2026-12-14)

| Phase | Status | Evidence |
|---|---|---|
| J0 Preparation | ✅ Done | `ci/jenkins` created from `main` at `93a36c0` |
| J1 Custom Jenkins image | ✅ Done | `jenkins/Dockerfile` (`FROM jenkins/jenkins:2.580.3-jdk21`), image `clientflow-jenkins:2.580.3-2`; commit `acd1dd5` |
| J2 Run Jenkins (volume, socket) | ✅ Done | `jenkins/compose.yaml`: `127.0.0.1:8080`, uid 1000 + group 0, `cap_drop: ALL`, 2 GB / 2 CPU; container healthy |
| J3 Setup and hardening | ✅ Done | Jenkins 2.580.3, security on, 1 executor, agent port disabled (`-1`); backup #1 |
| J4 Credentials | ✅ Done (closed in J6) | Credential ID `dockerhub-jenkins` (Global, username `hassancontainers`) is the only stored credential |
| J5 CI pipeline (no publish) | ✅ Done | Commit `acd1dd5`; job `ClientFlow-CRM-Jenkins` build #1 SUCCESS, 171 tests |
| J6 Credential fix | ✅ Done | Working login test (job then deleted); backup #2b |
| J7 Docker Hub publishing | ✅ Done | Commit `6a33e85734399dbf97ab4fad8c626dd9eeaa6dab`; builds #2 and #3 published; acceptance tests 1–3 passed (§12 J7) |
| J8 Poll SCM trigger | ✅ Done (on `ci/jenkins`) | Poll SCM `H/5 * * * *` set in the job page (config sha256 `9040d0cc…5be83`). Build #4 (`SCMTriggerCause`, commit `1335a77`) passed and published `jenkins-4-1335a77`; exactly one build (§12 J8). The webhook question stays open (`PROJECT_TRACKER.md` §13) |
| J9 Failure, recovery and evidence | ⏳ Not started | — |
| J10 Azure deploy stage | ⏳ Not started (Azure phase) | Depends on the decisions in `PROJECT_TRACKER.md` §13 |

## Approved decisions (input to this plan)

| Decision | Value |
|---|---|
| Where Jenkins runs | A Docker container on this PC (Docker Desktop, WSL 2 backend) |
| Docker storage | `D:\CRM\DockerDesktopWSL` (moved and verified) |
| How Jenkins runs Docker | **Option A:** controlled access to the existing Docker Engine through the Docker socket |
| Existing CI/CD | GitHub Actions: test → build + smoke → publish (working, publishes to Docker Hub) |
| Docker Hub repository | `hassancontainers/clientflow-crm` |
| Source repository | `https://github.com/hassanmehmood56/clientflow-crm.git`, branch `main` |
| Jenkins image (Q1) | `jenkins/jenkins:2.580.3-jdk21` |
| Trigger (Q2) | **Poll SCM every 5 minutes** (`H/5 * * * *`). No webhook relay |
| Jenkins Docker Hub tags (Q3, Q4) | `jenkins-<build-number>-<sha7>` and `jenkins-latest`, in `hassancontainers/clientflow-crm` |
| Azure deployment (Q5) | Jenkins deploys **only with manual approval**. The final automatic deployment strategy is decided in the Azure phase |
| GitHub commit status (Q6) | **Skipped.** No GitHub token in Jenkins |

Decisions approved by the project owner on 2026-12-12 (Phase J0).

## Facts this plan relies on

Checked 2026-12-12; ✔ = confirmed, ? = to verify during implementation.

- ✔ Latest Jenkins LTS: **2.580.3** (25 Nov 2026). Source: jenkins.io/changelog-stable.
- ✔ Jenkins requires **Java 21 or Java 25**. Java 17 has been unsupported since 2.555.1. Java 21 support is planned until Sep 2027, which outlasts the semester. Source: jenkins.io Java support policy.
- ✔ The official Docker install guide uses `FROM jenkins/jenkins:2.580.3-jdk21`, installs `docker-ce-cli`, mounts a named volume at `/var/jenkins_home`, and installs the plugin `docker-workflow`.
- ✔ Jenkins in Docker: at least **10 GB disk** recommended; a small team should have **4 GB+ RAM** and **50 GB+ disk**. Source: jenkins.io Docker install page.
- ✔ This PC: Ryzen 7 7730U (8 cores / 16 threads), 15.4 GB RAM, Docker VM limit about 8 GB, **C: 24.8 GB free, D: 254.6 GB free**. Docker data now lives on D:. Ports 8080 and 50000 are free.
- ✔ Local Docker Hub sign-in on this PC currently returns **401**. That needs fixing for manual Docker Hub use; Jenkins will use its own credential.
- ✔ The local checkout is on branch `ci/github-actions`, which is already merged. Switch to `main` first.
- ✔ Docker Hub currently has the tags `latest`, `93a36c0…` and `193d2099…`, all owned by GitHub Actions.
- ✅ Docker socket inside the container: `root:root`, mode 660 (verified in J2); handled with supplementary group 0 (§4.4).

---

## 1. Architecture overview

```
 Windows 11 (your PC)
 └─ Docker Desktop (WSL 2 VM, data on D:)
    ├─ Docker Engine  ◄─────────────── /var/run/docker.sock ───────────┐
    │   ├─ container: clientflow-jenkins (Jenkins LTS 2.580.3, JDK 21)  │
    │   │     UI: http://127.0.0.1:8080 (this PC only)                  │
    │   │     volume: clientflow_jenkins_home → /var/jenkins_home       │
    │   │     Docker CLI + Compose + Buildx ────────────────────────────┘
    │   │
    │   ├─ build-time sibling containers started BY Jenkins (temporary):
    │   │     python:3.12-slim (tests)
    │   │     clientflow-crm:jenkins-<build> + postgres:17 (smoke test, no host ports)
    │   │
    │   └─ your other containers (ollama, speaches, livekit) ← untouched,
    │         but reachable by anything with socket access (see §4)
    │
    └─ GitHub ◄── Jenkins polls main every 5 min (webhook optional, §6)
       Docker Hub ◄── Jenkins pushes ONLY jenkins-* tags (§9)
```

**Key idea.** Jenkins doesn't run Docker inside itself. It uses the Docker CLI to ask the **existing** Docker Engine to start containers next to it ("sibling containers"). That's simple and fast. It's also the source of the main security risk (§4).

### Files the implementation will add to the repository (proposed)

| File | Purpose |
|---|---|
| `jenkins/Dockerfile` | Custom Jenkins image: official LTS + Docker CLI, Compose and Buildx plugins + plugins |
| `jenkins/plugins.txt` | List of Jenkins plugins installed into the image |
| `jenkins/compose.yaml` | Starts the Jenkins container itself (volume, port, socket, limits) |
| `Jenkinsfile` | The pipeline definition, stored in Git |
| `compose.jenkins.yaml` | Small Compose override used only by the Jenkins smoke test: no host port, a unique image name |
| `JENKINS_GUIDE.md` | Beginner guide: start/stop, credentials, troubleshooting, evidence |

The existing files stay unchanged: application code, `Dockerfile`, `compose.yaml` and `.github/workflows/ci-cd.yml`.

---

## 2. Jenkins Docker image and version

| Choice | Decision | Why |
|---|---|---|
| Base image | `jenkins/jenkins:2.580.3-jdk21`, **pinned** | The official image at the exact current LTS. Pinning means every rebuild produces the same Jenkins. |
| Java | JDK 21, bundled in the image | Supported. Java 25 (`-jdk25`) is fine too, but the official docs use 21. **Nothing is installed on Windows.** |
| Not used | `jenkins/jenkins:latest` (weekly releases), the unpinned `lts` tag, any Java 17 image | Too unstable, not reproducible, or unsupported |
| Extra tools baked in | `docker-ce-cli`, `docker-compose-plugin`, `docker-buildx-plugin` from Docker's official apt repository | Needed to build images and run the smoke test through the socket |
| Python | **Not** installed in the Jenkins image | Tests run in a `python:3.12-slim` container, so the Python version matches the app and GitHub Actions exactly |
| Image name | `clientflow-jenkins:2.580.3-1` (local only, never pushed) | `-1`, `-2`, … count our own changes to the image |

**Upgrades:** change the `FROM` line, rebuild, then restart. Do this only after a backup (§11). Don't upgrade during the evidence-collection weeks.

---

## 3. Persistent data, container configuration and resources

### 3.1 Data volume

- A named Docker volume, **`clientflow_jenkins_home`**, mounted at `/var/jenkins_home`.
- It holds jobs, build history, plugins, encrypted credentials and configuration.
- It lives inside Docker's data disk, which is **now on D:**.
- Removing or recreating the container does **not** lose data, as long as the volume isn't deleted.
- Never run `docker volume prune` or `docker compose down -v` on the Jenkins stack.
- Expected size: about 0.5 GB of plugins plus about 0.5–2 GB of build history and workspaces, with cleanup in place (§11).

### 3.2 Container settings (`jenkins/compose.yaml`, proposed)

| Setting | Value | Reason |
|---|---|---|
| Compose project / container name | `clientflow-jenkins` | Clearly separate from the app stack (`clientflow-crm`) and from CI smoke stacks |
| Port | **`127.0.0.1:8080:8080`** | The Jenkins page is reachable **only from this PC**, never from your network |
| Agent port 50000 | **Not published** | Only the built-in node is used; no remote agents |
| Volumes | `clientflow_jenkins_home:/var/jenkins_home`, `/var/run/docker.sock:/var/run/docker.sock` | Data, plus Docker access (§4) |
| User | `jenkins` (uid 1000), **not root** | Socket permissions are fixed with a group, not by running as root (§4) |
| Memory / CPU limit | `mem_limit: 2g`, `cpus: 2` | Keeps Jenkins from starving the PC |
| Java heap | `JAVA_OPTS=-Xmx1g -Djenkins.install.runSetupWizard=true` | Leaves room inside the 2 GB limit |
| Restart policy | `restart: "no"` | You start Jenkins when you work on it. A stopped Jenkins can't be attacked, and RAM stays free |
| Timezone | `TZ=Asia/Karachi` | Build times match your clock |

### 3.3 Resource budget during a build (estimates, ?)

| Part | RAM |
|---|---|
| Jenkins controller | about 0.8–1.5 GB (limit 2 GB) |
| Test container (pytest) | about 0.3 GB |
| Smoke test: PostgreSQL + web (Gunicorn, 2 workers) | about 0.4 GB |
| **Total in the Docker VM** | **about 2–2.5 GB, within the VM's about 8 GB** |

Close heavy apps (many Chrome tabs, Ollama) during pipeline demos. Disk per build: about 280 MB per image, removed after each build (§11).

---

## 4. Controlled Docker Engine access: security implications ⚠️

### 4.1 What socket access really means

Mounting `/var/run/docker.sock` gives Jenkins **full control of Docker Engine**. That is effectively **administrator (root) access** to the Docker VM, and through it to much of this PC. Anyone who can run a pipeline step in Jenkins, or who compromises Jenkins, could:

- start a **privileged** container, or read and change **any** container or volume, including your Ollama, Speaches and LiveKit data and the PostgreSQL volumes;
- bind-mount Windows folders that Docker Desktop shares, such as `C:\Users\Dell`, and **read or change your files**;
- delete images or volumes, mine cryptocurrency, or pull malicious images;
- read secrets passed to other containers.

Running Jenkins as the non-root `jenkins` user **doesn't reduce this**. Whoever controls the socket controls Docker.

### 4.2 Why Option A is still acceptable here

- It's a single-user laptop and a demonstration project.
- Jenkins is reachable only from `127.0.0.1`.
- Only trusted code runs: your own `main` branch, with no fork pull requests.
- The alternatives (Docker-in-Docker sidecar, rootless DinD, remote agent VM) add complexity that doesn't suit a semester project.

### 4.3 Required controls (part of the acceptance criteria)

| # | Control | How |
|---|---|---|
| S1 | Local-only access | Port bound to `127.0.0.1` only. No port forwarding, ngrok or public tunnel to the Jenkins page |
| S2 | No anonymous access | Admin account with a strong password. "Logged-in users can do anything", or Matrix authorization with one admin |
| S3 | Only trusted code builds | A single Pipeline job on `main` of **your** repository. **No fork/PR builds** and no Multibranch on forks |
| S4 | Minimal plugins | Only the plugins in §5. Review plugin security warnings in **Manage Jenkins** |
| S5 | No secrets in code or logs | Jenkins Credentials + `withCredentials`. `docker login --password-stdin` with a **temporary `DOCKER_CONFIG`**, deleted after the build (§7) |
| S6 | Built-in node executors: 1 (set in J3) | No extra agents; agent port 50000 not published |
| S7 | Jenkins stopped when not in use | `restart: "no"`; `docker compose -p clientflow-jenkins stop` after work |
| S8 | Pipelines touch only their own resources | Every smoke stack uses `-p clientflow-ci-jenkins-<build>` (guarded on every call; never Jenkins' own `clientflow-jenkins` project). Cleanup is by exact, regex-checked names only. **Never** `docker system prune`, `docker volume prune` or `docker rm -f $(docker ps -aq)` |
| S9 | Keep it updated | Apply LTS security updates (§2). Re-check plugin warnings before demos |
| S10 | Treat backups as secrets | The backup contains encrypted credentials **and** their key (§11) |

### 4.4 Socket permission handling (verified in J2)

- Docker Desktop shares the socket into containers. Inside the container it is **`root:root`, mode 660** (verified in J2).
- Phase J2 checks with `stat -c '%U:%G %a %g' /var/run/docker.sock`.
- The `jenkins` user then gets access via `group_add: ["<that GID>"]` in `jenkins/compose.yaml`.
- If the GID is `0`, adding group 0 is the documented workaround on Docker Desktop. It grants no more power than the socket itself does, but **the container is still never run as root**.

### 4.5 Alternatives (rejected for now; mention in the report)

- **Docker-in-Docker sidecar (Option B):** isolates builds from your other containers, but needs a **privileged** container plus TLS certificates. It's more complex and also privileged.
- **Socket proxy** (for example a filtered Docker API proxy): the build and compose stages need most of the API anyway, so it adds little.
- **Separate agent VM:** best isolation, but too heavy for a laptop and a semester project.

---

## 5. Initial setup and plugins

### 5.1 First start

1. Read the one-time unlock password from the container's log or `secrets/initialAdminPassword`. **You** paste it into the browser; it's never written in chat or documents.
2. Choose **Select plugins to install**, then **None**. Plugins come from `plugins.txt` and are already in the image.
3. Create the admin user. You type the password; store it in your password manager.
4. Jenkins URL: `http://127.0.0.1:8080/` (set in J3; matches the 127.0.0.1 port binding).
5. Security hardening:
   - Authorization: logged-in users only.
   - Anonymous read: off.
   - CSRF protection: on (the default).
   - Built-in node executors: **1** (changed from 2 by the J3 instruction).
   - Agent TCP port: disabled.

### 5.2 Plugins (`jenkins/plugins.txt`)

| Plugin ID | Why |
|---|---|
| `workflow-aggregator` | Pipeline (Jenkinsfile) support |
| `git` | Clone from GitHub |
| `github` | GitHub project link in the job page. Webhook and commit status are not used (Q2, Q6); J1 may drop this plugin if nothing needs it |
| `docker-workflow` | Installed, but **not used for the test stage**: `docker.image().inside()` would mount `jenkins_home` into the test container (J5 refinement R1) |
| `credentials-binding` | `withCredentials` for Docker Hub and Azure secrets |
| `junit` | Show pytest results and trends |
| `timestamper` | Timestamps in the console log |
| `ws-cleanup` | `cleanWs()` after builds |
| `pipeline-stage-view` | Stage view, for screenshots |
| `matrix-auth` | Optional: fine-grained permissions |
| `pipeline-graph-view` | Optional: modern pipeline graph for evidence |

Plugins are installed at image build time with `jenkins-plugin-cli --plugin-file plugins.txt`. The exact resolved versions are recorded in `JENKINS_GUIDE.md` for reproducibility. **Blue Ocean is not used**; it's no longer recommended.

---

## 6. GitHub integration and triggers

### 6.1 Job type

- One **Pipeline** job named `clientflow-crm`, using **Pipeline script from SCM**.
  - Repository: `https://github.com/hassanmehmood56/clientflow-crm.git`.
  - Branch: `*/main`.
  - Script path: `Jenkinsfile`.
- No credentials are needed to clone, because the repository is public.
- **As implemented (J5–J8):** the job is named **`ClientFlow-CRM-Jenkins`**. Its branch specifier is **`*/ci/jenkins`**, with lightweight checkout. Since J8 it has the trigger **Poll SCM `H/5 * * * *`**, set in the job page (§12 J8). Switching the branch to `*/main` is planned once `ci/jenkins` is merged (J7 branch policy). The planned name `clientflow-crm` was not used.

### 6.2 Trigger: why not a plain webhook

GitHub webhooks need a **public URL**. Jenkins here is deliberately reachable only on `127.0.0.1` (control S1), so GitHub can't call it directly.

| Option | Verdict |
|---|---|
| **A. Poll SCM**, `H/5 * * * *` | ✅ **Recommended.** Jenkins checks GitHub every about 5 minutes and builds only when `main` has a new commit. Nothing is exposed. |
| B. Webhook through a relay (a smee.io channel plus a small client container forwarding only to `/github-webhook/`) | ⚠️ **Not approved; not part of the plan.** It could be reconsidered only by a new decision. A third-party relay whose channel URL must be kept private. |
| C. Public tunnel (ngrok, Cloudflare Tunnel) to Jenkins | ❌ **Rejected.** Exposes a Jenkins with Docker socket access to the internet |

### 6.3 Commit status in GitHub: SKIPPED (decision Q6)

- Jenkins could mark commits with a ✔/✖ "jenkins" status, but that needs a fine-grained GitHub token.
- **Decision: skipped.** Jenkins holds no GitHub credential. Cloning the public repository needs none.

---

## 7. Credentials management

**Rules:**
- Secrets live only in **Jenkins Credentials**, encrypted in `jenkins_home`.
- They're never in the Jenkinsfile, Git, the guide, screenshots or chat.
- **You** create each credential in the Jenkins web page. No one types a secret into chat.

| Jenkins credential ID | Type | Contents | When |
|---|---|---|---|
| `dockerhub-jenkins` | Username with password | Username `hassancontainers`; password = a dedicated Docker Hub personal access token (Read & Write), **stored only in Jenkins Credentials** (encrypted in `jenkins_home`). The token's value is never documented; it is **not** the GitHub Actions token | J4 (replaced in J6) |
| ~~`github-status-token`~~ | — | **Not created**: commit status skipped (Q6) | — |
| `azure-sp-clientflow` | Azure Service Principal (Azure Credentials plugin) or 3× Secret text (client ID, secret, tenant) + subscription ID | Service principal limited to the ClientFlow resource group / web app | Azure phase only |

**Handling in the pipeline (as implemented in J7, `publishImage()` in the `Jenkinsfile`):**
- `DOCKER_CONFIG` is set (with `withEnv`) to a per-build folder `<workspace>@tmp/docker-config-<BUILD_TAG>`, outside the checkout. It is created with `mkdir -m 700` (no `-p`), so it is always new; Preflight fails the build if a stale one exists.
- `withCredentials([usernamePassword(credentialsId: 'dockerhub-jenkins', usernameVariable: 'DH_USER', passwordVariable: 'DH_TOKEN')])` wraps **only** the login step:
  1. `set +x` (the shell steps never trace anyway: they start with a `#!/bin/bash` shebang);
  2. `DH_USER` must equal the repository namespace `hassancontainers`;
  3. `printf '%s' "$DH_TOKEN" | docker login --username "$DH_USER" --password-stdin` (`printf` is a shell built-in, so the token never appears in a process list); the login output is shown only on failure, without the "stored unencrypted" warning.
- Existence check, pushes and digest checks run **after** `withCredentials` has ended, so the token is no longer in the environment; the login is carried only by the temporary `config.json`.
- Success or failure: `docker logout` and `rm -rf` of the temporary folder (path checked with a `case` pattern), then a check that it is gone. `post { cleanup }` removes it again and checks that no `config.json` is left in `<workspace>@tmp`.
- That way the token is never stored in `~/.docker/config.json` in the Jenkins volume, in the repository or in an image layer. Jenkins masks the bound values in logs.
- A pasted value can carry a trailing line break, as the GitHub variable did. Paste carefully. The pipeline also checks the username format before logging in.

**Rotation and revocation:** delete the token in Docker Hub or GitHub, then update the credential in Jenkins. A separate token per system (Actions vs Jenkins) means revoking one doesn't break the other.

---

## 8. Jenkinsfile architecture

Declarative pipeline, stored in Git, mirroring the GitHub Actions stages so the two can be compared in the report.

```
Checkout ─► Preflight ─► Test ─► Build image ─► Smoke test ─► Publish ─► (Deploy: future)
                                                              main + ci/jenkins  manual approval
                                                              (J7, temporary)
post { always: junit + archive reports | success: build description |
       cleanup (runs LAST): ciCleanup() -- guarded removal + verification + cleanWs }
Publish also logs out and deletes its temporary DOCKER_CONFIG itself, on success and failure.
```

**Pipeline-wide options:**
- `disableConcurrentBuilds()`: one build at a time, so no tag or port races.
- `timeout(time: 30, unit: 'MINUTES')`.
- `buildDiscarder(logRotator(numToKeepStr: '15', artifactNumToKeepStr: '5'))`.
- `timestamps()`.
- Environment:
  - `IMAGE_NAME = 'hassancontainers/clientflow-crm'`;
  - `CI_IMAGE = "clientflow-crm:jenkins-${BUILD_NUMBER}"`;
  - `COMPOSE_PROJECT_NAME = "clientflow-ci-jenkins-${BUILD_NUMBER}"` (R2; not `clientflow-jenkins-…`, which is Jenkins' own project prefix);
  - `TEST_CONTAINER = "clientflow-ci-jenkins-${BUILD_NUMBER}-test"`, `PY_IMAGE = 'python:3.12-slim-trixie'`.
- **As implemented in J5 (`Jenkinsfile`):** see `JENKINS_J5_PLAN.md` R1–R12. Key differences from the table below: the Test stage uses a mount-free container (R1); diagnostics are collected in the Smoke stage's own `post`, and all removal happens in pipeline-level `post { cleanup }` (R8); Publish was added in J7 (§12 J7).

| Stage | What it does | Pass condition |
|---|---|---|
| **Checkout** | `checkout scm`; record `GIT_COMMIT` and the short 7-character SHA | Commit SHA is 40 hex characters |
| **Preflight** | `docker version`, `docker compose version`; confirm the Docker Hub tag rules (§9); show disk free | Docker reachable |
| **Test** | ~~Runs in `agent { docker { … } }` with `--volumes-from`~~ **Replaced (R1):** a throwaway `python:3.12-slim-trixie` container with **no mounts**, uid 1000, 1 GB / 1 CPU; source copied in with `git archive | docker cp`, report copied out. Steps: create a venv in `/tmp`; `pip install -r requirements.txt`; `pytest -v --junitxml=reports/junit.xml`; `flask db upgrade` + `flask db check` on a temporary SQLite file with a generated `SECRET_KEY` | All tests pass, no migration drift. The JUnit report is published even on failure |
| **Build image** | `docker build --provenance=false --sbom=false -t $CI_IMAGE --label org.opencontainers.image.revision=$GIT_COMMIT --label org.clientflow.ci=jenkins …` (J7: no attestations, same as GitHub Actions) | Image builds. Its ID is recorded |
| **Smoke test** | `docker compose -f compose.yaml -f compose.jenkins.yaml`, with temporary random credentials. Sequence: db up `--wait` → `run --rm web flask db upgrade` → `flask db check` → web up `--no-build --wait` → checks **inside** the web container with Python `urllib`: `/health` returns 200 with `"status":"ok"`, `/login` returns 200 → `id -u` ≠ 0 → db has no published port | Same checks as GitHub Actions |
| **Publish** | **As implemented in J7:** `when { expression { GIT_BRANCH is origin/main or origin/ci/jenkins } }` (`when { branch }` does not work in a plain Pipeline job). Tag the **same tested image** twice (no rebuild), refuse if the per-build tag already exists on Docker Hub, push both Jenkins tags (§9), verify the manifest digests (§12 J7), record image/commit/tags/digest in the build description and `reports/publish.txt` | Push succeeds, digests match |
| **Deploy** | **Not in this milestone.** Added in the Azure phase (§10), behind `input` approval | — |
| `post` | **As implemented:** `always`: `junit` + `archiveArtifacts reports/**` (no removal). `success`: build description. `cleanup` (Jenkins runs it after every other `post` block, whatever the result): `ciCleanup()` — guarded `compose down -v` of this build's project, exact test container, local publish tags (only if they still point to this build's image), `clientflow-crm:jenkins-<n>`, smoke env file and temporary `DOCKER_CONFIG`, then leftover/baseline verification and `cleanWs()`. Smoke-failure diagnostics (`compose ps -a`, `logs --tail 200`) come from the Smoke stage's own `post { unsuccessful }`, before anything is removed. Three cleanup layers are described in §11.3 | Nothing left behind (§11) |

### Why a Compose override (`compose.jenkins.yaml`)

With socket access, the smoke stack runs on the **host's** Docker Engine. The base `compose.yaml` publishes `8000:8000`, so it would collide with your local app or another stack. The override:

- sets `web.ports: !reset []`, publishing no host port. Supported by Compose 2.24+; you have 5.7.0;
- sets `web.image: ${CI_IMAGE}`, so Jenkins never overwrites your `clientflow-crm:local` image.

Health checks run inside the container, because `127.0.0.1` inside Jenkins isn't the host.

### Mirroring GitHub Actions without duplicating it

- Both pipelines call the same `Dockerfile` and `compose.yaml`, and run the same tests and checks.
- **Neither system depends on the other.** Jenkins doesn't trigger or read GitHub Actions.

---

## 9. Image tagging strategy: no conflicts with GitHub Actions

| Owner | Tags | Moves? |
|---|---|---|
| **GitHub Actions** (existing) | `<40-character SHA>`, `latest`, `vX.Y.Z` | `latest` moves |
| **Jenkins** (new) | `jenkins-<BUILD_NUMBER>-<sha7>`, for example `jenkins-12-93a36c0` | No, one tag per build |
| **Jenkins** (new) | `jenkins-latest` | Yes, the newest successful Jenkins build |

**Enforcement:**
- The Jenkinsfile publish step accepts tags only if they match `^jenkins-[0-9]+-[0-9a-f]{7}$` or equal `jenkins-latest`.
- It **refuses** `latest`, any 40-character SHA, and `v*` tags.
- The GitHub Actions workflow already pushes only its own tag families, and Jenkins never pushes those.

**Result:**
- Both systems can build the same commit without overwriting each other.
- The same commit built by both gets **different digests**, because the builds aren't byte-identical. That's expected, and is good evidence that two independent pipelines exist.

**Alternative (not chosen):** a separate repository `hassancontainers/clientflow-crm-jenkins`. That gives cleaner isolation, but splits the evidence across two repositories and needs another token scope. A tag prefix is simpler.

---

## 10. Future Azure deployment (planned only, not in this milestone)

- **Target:** Azure App Service for Containers. Production database to be decided (Azure Database for PostgreSQL is likely; **not SQLite**).
- **Who deploys: one rule to avoid races.** To decide in the Azure phase. Recommended:
  - GitHub Actions deploys automatically after publish on `main`, **or** Jenkins deploys, **but not both automatically**.
  - If both are demonstrated, Jenkins deploys only through a **manual `input` approval**.
  - Every deploy uses an **immutable tag** (`<sha>` or `jenkins-<n>-<sha7>`), never `latest`.
- **Jenkins deploy stage (later):**
  1. Run in an `mcr.microsoft.com/azure-cli` container.
  2. Log in with `azure-sp-clientflow`. The service principal is limited to the ClientFlow resource group, with only the roles it needs.
  3. Point the web app at the chosen tag.
  4. Run `flask db upgrade` as a controlled migration step.
  5. Wait for `/health` to return 200.
  6. If it doesn't, **roll back** to the previously recorded tag and verify `/health` again.
- **Migrations warning:** rolling back the image does **not** undo a database migration (CLAUDE.md §12). Migrations must stay backward-compatible.

---

## 11. Backup, recovery and cleanup

### 11.1 Backup

- **What:** the `clientflow_jenkins_home` volume, excluding `workspace/` and caches.
- **How (later, documented exactly):** stop Jenkins, then archive the volume to a dated `.tar.gz`, for example `D:\CRM\backups\jenkins-home-YYYYMMDD.tar.gz`, using a temporary `alpine` container.
- **When:** after initial setup (J3), after credentials (J4), and before every Jenkins upgrade.
- ⚠️ The archive contains `secrets/master.key` **and** the encrypted credentials. **Treat it as a secret:** keep it off GitHub, out of the repository folder and out of cloud shares.
- **Configuration as code:** the Jenkinsfile, `jenkins/Dockerfile`, `plugins.txt` and `jenkins/compose.yaml` are in Git. Jenkins can be rebuilt from Git plus the backup, or from Git plus re-entering the credentials.

### 11.2 Recovery

- **Container broken:** `docker compose -p clientflow-jenkins up -d --force-recreate`. Data is safe in the volume.
- **Volume lost:** restore the archive into a new volume, start Jenkins, and log in.
- **Total loss:** rebuild the image from Git, run the setup wizard again, re-create the credentials, and re-create the job (Pipeline from SCM).

### 11.3 Cleanup (automatic, scoped)

| What | How | Never |
|---|---|---|
| Smoke stacks | `docker compose -p clientflow-ci-jenkins-<n> down -v --remove-orphans` in `post { cleanup }`, through the guarded helper (R10, R11) | Touch other Compose projects |
| CI images | `docker image rm` of the build's own tags: first the local publish tags `hassancontainers/clientflow-crm:jenkins-<n>-<sha7>` and `:jenkins-latest` (only if they still point to this build's image), then `clientflow-crm:jenkins-<n>`. Verified: the build's image ID is gone and every pre-existing local `hassancontainers/clientflow-crm` tag is unchanged. Optional, manual only: `docker image prune -f --filter label=org.clientflow.ci=jenkins` | `docker system prune`, `docker image prune -a` without the label filter, `image rm -f`, removal by ID |
| Workspaces | `cleanWs()` after each build | — |
| Build history | Keep 15 builds, artifacts for 5 | — |
| Build cache | Optional manual `docker builder prune --filter until=168h`, shown to you first | Automatic cache wipes |
| Docker Hub `jenkins-*` tags | Optional manual cleanup in the Docker Hub UI at semester end | Deleting GitHub Actions tags |

**Three cleanup layers (J7):**

| Layer | When it runs | What it removes |
|---|---|---|
| 1. Publish-stage logout (`publishImage()`, logout step) | At the end of Publish, on success **and** on any failure, abort or timeout caught by the stage | `docker logout`, then `rm -rf` of this build's temporary `DOCKER_CONFIG` (after a path-pattern check), then a check that it is gone |
| 2. Pipeline `post { cleanup }` (`ciCleanup()`) | After every build, whatever the result (normal Jenkins control flow, including a single Abort or a timeout) | Smoke stack, test container, local publish tags, CI image, smoke env file, temporary `DOCKER_CONFIG` again; verifies no `config.json` remains in `<workspace>@tmp`; `cleanWs()` |
| 3. Manual hard-kill recovery (§11.4) | Only when Groovy code could not run at all | The one stale temporary `DOCKER_CONFIG` folder of the affected build, after inspection |

### 11.4 Hard-kill recovery (temporary Docker configuration)

Layers 1 and 2 are Groovy code. They **cannot run** if the build is hard-killed: Abort followed by "Terminate"/"Kill", the Jenkins container or Docker Desktop stopping mid-build, or the PC losing power during Publish. Then:

- A temporary Docker client folder may remain at `/var/jenkins_home/workspace/ClientFlow-CRM-Jenkins@tmp/docker-config-jenkins-ClientFlow-CRM-Jenkins-<n>` inside the Jenkins volume. If the kill happened after login, its `config.json` holds the Docker Hub login (base64-encoded token).
- The next build's Preflight **fails** with "Stale temporary DOCKER_CONFIG found". That is intentional.

**Procedure (manual, with your approval at each step):**
1. **Do not start another publishing build** until the leftover has been inspected.
2. List the temporary area **read-only** and identify the exact folder: `docker exec clientflow-jenkins ls -la /var/jenkins_home/workspace/ClientFlow-CRM-Jenkins@tmp/`.
3. Confirm the folder belongs to the affected build: its name must be exactly `docker-config-jenkins-ClientFlow-CRM-Jenkins-<n>`, where `<n>` is the killed build's number (check the build page and the folder's timestamp). **Never print the contents of `config.json`.**
4. Remove **only that exact folder**, by its full literal path (no wildcards, no variables): `docker exec clientflow-jenkins rm -r /var/jenkins_home/workspace/ClientFlow-CRM-Jenkins@tmp/docker-config-jenkins-ClientFlow-CRM-Jenkins-<n>`. Then list the temporary area again to confirm it is gone.
5. If there is any reason to believe the token may have been exposed (the folder was copied, backed up, read, or left for a long time), **rotate the PAT**: create a new token in Docker Hub, update the password of `dockerhub-jenkins` in Jenkins, then revoke the old token in Docker Hub. The GitHub Actions token is separate and unaffected.
6. Check Docker Hub read-only for a partial publication (J7 failure table) before the next build.

**Never:** delete or recreate the `clientflow_jenkins_home` volume, delete the whole workspace or `@tmp` area, remove other jobs' or builds' data, or use wildcards for this removal. Backups are made with Jenkins stopped and exclude `workspace/`, so this folder is never in a backup.

---

## 12. Implementation phases and acceptance criteria

Each phase ends with a report and **your approval**. Nothing is committed or pushed without your explicit go-ahead, as CLAUDE.md requires.

### J0: Preparation (no installs)

- Switch the local checkout to `main` and pull. Create branch `ci/jenkins` when approved.
- Re-sign in to Docker Hub in Docker Desktop (fixes the local 401; optional for Jenkins itself).
- Decide the open questions in §13.
- **Accept when:** `git status` on `ci/jenkins` shows no tracked changes, and only this plan as an uncommitted file; decisions are recorded.
- **Result (2026-12-12):** ✅ Done. `ci/jenkins` was created from `main` at `93a36c0`, which is in sync with `origin/main`. Decisions are recorded in the table at the top and in §13. Re-signing in to Docker Hub is still your action, and optional.

### J1: Custom Jenkins image (files + build, no container)

- Create `jenkins/Dockerfile` (FROM `jenkins/jenkins:2.580.3-jdk21`, plus the Docker CLI, Compose and Buildx) and `jenkins/plugins.txt`.
- Build `clientflow-jenkins:2.580.3-1`.
- **Accept when:**
  - the image builds;
  - `docker run --rm --entrypoint java clientflow-jenkins:2.580.3-1 -version` shows 21;
  - `jenkins --version` shows `2.580.3`;
  - `docker --version`, `docker compose version` and `docker buildx version` work inside the image;
  - the plugin list is printed;
  - the image is 1.5 GB or smaller (? estimate);
  - C: free space is unchanged, because the data is on D:.
- **Result (2026-12-12/13):** ✅ Done. `clientflow-jenkins:2.580.3-1` built; refined to `clientflow-jenkins:2.580.3-2` (`9a3edf479578`, 1.04 GB): plugin cache removed, accurate OCI labels. 77 plugins, 0 security warnings. Both images kept.

### J2: Run Jenkins with volume and socket access

- Create `jenkins/compose.yaml`. Start the project `clientflow-jenkins`.
- Inspect the socket GID and apply the `group_add` fix (§4.4).
- **Accept when:**
  - the container is running as uid 1000 (`id`);
  - the volume `clientflow_jenkins_home` exists;
  - `http://127.0.0.1:8080` shows the unlock page;
  - the port is **not** reachable on the PC's network IP (port listening only on 127.0.0.1);
  - 50000 is not published;
  - `docker ps` works **inside** the Jenkins container as the `jenkins` user;
  - memory limit 2 GB, as shown by `docker stats`;
  - your other containers are untouched.
- **Result (2026-12-12):** ✅ Done. Container `clientflow-jenkins` healthy, uid 1000 + supplementary group 0, 127.0.0.1:8080 only, no agent port (`JENKINS_SLAVE_AGENT_PORT=-1`), `cap_drop: ALL`, `no-new-privileges`, 2 GB / 2 CPU / 1 GB heap, `restart: "no"`.

### J3: Initial setup and hardening

- Unlock, create the admin (you), verify plugins, apply the security settings (§5.1), make backup #1.
- **Accept when:**
  - logged-out visitors see only the login page;
  - the agent port is disabled;
  - executors are set to 1 (J3 instruction; was 2);
  - no plugin security warnings;
  - the backup archive exists and its size is noted;
  - Jenkins restarts (`stop` then `start`) with all settings kept.
- **Result (2026-12-13):** ✅ Done. Single admin account (form login verified); anonymous access 403, sign-up disabled, CSRF on; system message "ClientFlow CRM Jenkins", time zone Asia/Karachi, URL `http://127.0.0.1:8080/`, 1 executor, global retention 15 builds / 5 artifacts, timestamps for all pipelines. Backup #1: `D:\CRM\backups\jenkins-home-20261213-0023.tar.gz` (folder restricted to owner, SYSTEM, Administrators).

### J4: Credentials

- You create a dedicated Docker Hub PAT (Read & Write) and add it as the credential `dockerhub-jenkins` (username `hassancontainers`) in the Jenkins page.
- **Accept when:**
  - the credential is listed by **ID only**;
  - a temporary test job that only runs `docker login` + `docker logout` with a temporary `DOCKER_CONFIG` succeeds;
  - the console shows `****` and no token;
  - no `config.json` with auth is left in `jenkins_home`;
  - the test job is deleted;
  - backup #2 is made.
- **Result (2026-12-13):** ⚠️ Partly done. Credential `dockerhub-jenkins` stored (username `hassancontainers`, secret encrypted). Temporary login check: **FAIL** (`unauthorized: incorrect username or password`); cleanup worked (temporary `DOCKER_CONFIG` removed, no `config.json`, no push or pull); test job deleted. Backup #2: `jenkins-home-20261213-0051.tar.gz`. **Closed in J6 (below).**

### J5: Pipeline job, CI stages only (no publish)

- Add the `Jenkinsfile` with Checkout → Preflight → Test → Build → Smoke, and `compose.jenkins.yaml`. Design: `JENKINS_J5_PLAN.md` (R1–R12, approved 2026-12-13). No credential is used.
- Create the job pointing at `ci/jenkins` for testing.
- **Accept when:**
  - a manual build passes all stages;
  - the JUnit trend shows the real test count, currently 171;
  - the smoke checks pass;
  - after the build there are no `clientflow-ci-jenkins-*` containers, volumes or networks and no `clientflow-crm:jenkins-*` images;
  - `clientflow-crm:local` is unchanged;
  - GitHub Actions is unaffected.
- **Result (2026-12-13):** ✅ Done. Committed as `acd1dd5` on `ci/jenkins` and pushed. Job `ClientFlow-CRM-Jenkins` (Pipeline from SCM, branch `*/ci/jenkins`, lightweight checkout, no triggers). Build #1: SUCCESS in 270 s, 171 tests passed, smoke checks passed, cleanup verified (no leftovers, `clientflow-crm:local` and all pre-existing volumes unchanged).

### J6: Credential fix and publishing prerequisites

- **Result (2026-12-13):** ✅ Done.
  - You replaced the token in `dockerhub-jenkins` with a new Docker Hub PAT; your temporary job `DockerHub-Credential-Test` logged in successfully (temporary `DOCKER_CONFIG`, `--password-stdin`, logout) and was then **deleted**.
  - Backup #2b (contains the new, working credential): `D:\CRM\backups\jenkins-home-20261213-2223.tar.gz`, 121,002,633 bytes, SHA-256 `13b0ea3a0be781215cdb581a5c8fde9c3666ee72970626b4312a7d7efe29c6af`, 1,702 files; access limited to your Windows user, SYSTEM and Administrators. Backups #1 and #2 unchanged.
  - Build audit: Jenkins' Buildx v0.39.1 (BuildKit v0.34.2) supports `--provenance=false --sbom=false`; GitHub Actions already uses `provenance: false`, `sbom: false`; J5's build #1 had produced a manifest list with a provenance attestation.

### J7: Publish stage (originally planned as J6)

**Approved decisions (2026-12-13):**

| Decision | Value |
|---|---|
| Publishing branches | `origin/main` **and** `origin/ci/jenkins`, **temporarily**. Reduce to `origin/main` only when `ci/jenkins` is merged |
| Repository | `hassancontainers/clientflow-crm` (constant in the Jenkinsfile) |
| Credential | `dockerhub-jenkins`, username `hassancontainers` |
| Tags | `jenkins-<BUILD_NUMBER>-<sha7>` (never moves, never overwritten) and `jenkins-latest` (moves) |
| Build settings | `--provenance=false --sbom=false` in the Build stage only; `.github/workflows/ci-cd.yml` unchanged |
| Azure | Not in J7 |

**Stage order:** Checkout → Preflight → Test → Build image → Smoke test → **Publish** → `post` (always: JUnit + artifacts; success: description; cleanup: guarded removal and verification).

**Branch policy:**
- `when { expression { publishBranchAllowed() } }`: `GIT_BRANCH` must be exactly `origin/main` or `origin/ci/jenkins`. Any other branch: Publish is **skipped** with a log line saying why; the build can still be SUCCESS.
- Checkout logs whether publishing is enabled for the branch.

**Publishing is impossible after a failure:** declarative skips every later stage once a stage fails, so Publish never runs unless Test, Build and Smoke passed. `publishImage()` re-checks the branch and `currentBuild.currentResult == 'SUCCESS'` before any credential is used.

**Publish steps (`publishImage()`):**
1. Guards: name guard (R3), publish-name guard (§9), tested image ID known (`sha256:` + 64 hex).
2. Local tags: `$CI_IMAGE` must still have the tested ID and the labels `revision = <commit>`, `org.clientflow.jenkins.build = <n>`. Refuse if either local publish tag already exists (Jenkins never moves a tag it did not create; Preflight checks this too, so the build fails early). `docker tag` twice, then both tags must resolve to the tested image ID. **No rebuild.**
3. Login (credential handling: §7).
4. Per-build tag must **not exist** on Docker Hub (`docker buildx imagetools inspect`): if it exists → fail, nothing pushed; if the answer is not a clear "not found" (network, rate limit) → fail closed, nothing pushed. Uniqueness matters because build numbers restart if the job is ever recreated.
5. Record the digest of GitHub Actions' `latest` tag. **Mandatory:** if it cannot be read or is not a valid `sha256:` digest, Publish fails before the first push (nothing pushed).
6. Push `jenkins-<n>-<sha7>` and verify it; only then push `jenkins-latest` and verify it.
7. Write `reports/publish.txt` (repository, tags, manifest digest, media type, commit, branch, build, local image ID, what the digest was verified against, GitHub Actions `latest` status); it is archived with the build. The build description shows the tags and the digest.
8. Success or failure: logout and removal of the temporary `DOCKER_CONFIG`.

**Digest verification (manifest digests only; the local image ID is never assumed to equal a registry digest):**
- Read back from Docker Hub with `docker buildx imagetools inspect --format '{{.Manifest.Digest}}'`; must match `^sha256:[0-9a-f]{64}$`.
- The per-build tag's manifest must be a **single image manifest** (`application/vnd.oci.image.manifest.v1+json` or `application/vnd.docker.distribution.manifest.v2+json`), proving provenance/SBOM are off, and its `org.opencontainers.image.revision` label must equal the commit.
- Compared with the pushing side: the digest that `docker push` reported and/or the local image's `RepoDigests` entry. At least one must be available, and every available one must match; otherwise the build fails.
- `jenkins-latest` must serve the same manifest digest as the per-build tag; the per-build tag is re-read and must be unchanged.
- GitHub Actions' `latest` must have the same digest before and after: it is always read before the first push and again after both Jenkins tags are published. A successful publishing build therefore always proves `latest` was unchanged; there is no "not checked" path.
- Whether the local image ID equals the digest is only printed for information.

**Failure behaviour:**

| Failure | Result |
|---|---|
| Test, Build or Smoke fails | Publish skipped; nothing pushed; J5 cleanup unchanged |
| Branch not allowed | Publish skipped |
| Guard, label or local-tag check fails | Fails before login; nothing pushed |
| Username mismatch or login fails | Fails before any push; temporary config removed |
| Per-build tag already on Docker Hub, or existence unknown | Fails; nothing pushed |
| GitHub Actions `latest` cannot be read, or its digest is invalid, before publishing | Fails; nothing pushed |
| `latest` cannot be re-read, or its digest changed, after publishing | Fails after both Jenkins tags were pushed (they stay; see rollback); investigate who changed `latest` |
| Per-build push or its verification fails | `jenkins-latest` not moved; FAILURE with the reason |
| `jenkins-latest` push or verification fails | Per-build tag exists (harmless); `jenkins-latest` may still point to the previous build; FAILURE |
| Single Abort or timeout (stage limit 15 min, build limit 30 min) | The interruption is caught in `publishImage()`: logout and temporary-config removal run (layer 1), the build ends ABORTED/FAILURE, and `post { cleanup }` runs as well (layer 2). Whatever was already pushed stays (see rollback) |
| Hard kill (Terminate/Kill, Jenkins or Docker stopped) | No Groovy cleanup runs; the temporary config may remain; the next build's Preflight fails until the manual recovery in §11.4 is done |

**Cleanup additions (`ciCleanup()`):** step 3a removes the local publish tags (exact names, only if they still point to this build's image; never `-f`, never by ID) before step 3 removes `clientflow-crm:jenkins-<n>`; verification checks that the build's image ID is gone, that every local `hassancontainers/clientflow-crm` tag that existed before the build (Preflight baseline, e.g. `:latest`) still points to the same image, and that no `config.json` is left in `<workspace>@tmp`.

**Rollback:**
- Pipeline: `git revert` the J7 commit on `ci/jenkins` → builds return to J5 behaviour.
- Bad image under `jenkins-latest`: re-point it on the registry to a known-good per-build tag, manually and only with approval: `docker buildx imagetools create -t hassancontainers/clientflow-crm:jenkins-latest hassancontainers/clientflow-crm:jenkins-<good>`.
- Bad per-build tag: leave it (it only identifies that build) or delete it in the Docker Hub UI. GitHub Actions tags are never touched.
- Credential compromise: revoke the PAT in Docker Hub, update `dockerhub-jenkins`; the GitHub Actions token is separate.
- Jenkins state: restore backup #2b.

- **Accept when:**
  - a build of `ci/jenkins` passes all six stages (171 tests, smoke);
  - Docker Hub has `jenkins-<n>-<sha7>` and `jenkins-latest` with **identical manifest digests** and a single image manifest whose revision label is the commit;
  - **Read-only before/after evidence (manual, no login):** immediately before and after the publishing build, record with `docker buildx imagetools inspect <ref> --format '{{.Manifest.Digest}}'` (or the Docker Hub tags page):
    - `hassancontainers/clientflow-crm:latest`;
    - every full 40-character commit-SHA tag pushed by GitHub Actions (currently `93a36c0152fa32b4130d5f096e88caf93ba71456`), plus the older manual tag `193d2099a83eb2a6b9eba44f7b6484aeb9b72561`;
    - every `v*` tag, if any exists (none exist on 2026-12-13);
    - and the full tag list.
    All of these digests must be identical before and after; the only tags that may be new or changed are `jenkins-<n>-<sha7>` and `jenkins-latest`;
  - note: the pipeline itself automatically checks **only** `latest` (before/after digest comparison in Publish). The SHA and `v*` tags are protected by the tag guard (Jenkins never pushes them) and are verified by the manual evidence above, not by the pipeline;
  - the console shows no token and no "stored unencrypted" warning;
  - after the build: no temporary `DOCKER_CONFIG`, no `config.json` in `jenkins_home`, no local `jenkins-*` tags, no CI image, containers, volumes or networks; `clientflow-crm:local` and the local `latest`/SHA tags unchanged;
  - a second build moves `jenkins-latest` and keeps the first per-build tag;
  - a build on a branch that may not publish skips Publish.
- **Result (2026-12-13/14):** ✅ **Done. All acceptance criteria met.**
  - **Commit:** `6a33e85734399dbf97ab4fad8c626dd9eeaa6dab`, `ci(jenkins): add Docker Hub publishing stage (J7)`, on `ci/jenkins`, pushed. `origin/ci/jenkins` is at the same commit.
  - **Test 1, first publishing build (#2):** SUCCESS, 171 tests, all six stages. Published `jenkins-2-6a33e85` and `jenkins-latest`, both with manifest digest `sha256:6cd704983443ab6a7e4f2d354d09ccc0be2e917f464fbf371efc7b62dc4a261e`. Each is a single OCI image manifest with revision label `6a33e85…`.
  - **Test 2, second publishing build (#3):** SUCCESS, 171 tests. Published `jenkins-3-6a33e85`. `jenkins-latest` moved to the same digest, `sha256:539dd9112de66a41729e04afc6e5fcf4bf52dcf7414cc2486ea381eee2cfacaa`. `jenkins-2-6a33e85` was kept, unchanged.
  - **Digest verification:** both builds' archived `reports/publish.txt` record the per-build tag, `jenkins-latest` and the same manifest digest. The digest was verified against the `docker push` output and the local `RepoDigests`. Read-only, anonymous Docker Hub checks matched them.
  - **GitHub Actions tags unchanged:** before #2, after #2 and after #3:
    - `latest` and `93a36c0152fa32b4130d5f096e88caf93ba71456` stayed `sha256:7ff751707361596829defc51be25509bfb995e31fef633d8a94349fd2a0e6e24`;
    - the manual tag `193d2099a83eb2a6b9eba44f7b6484aeb9b72561` stayed `sha256:6098ff8ff8fafe56db061fe932eab09fbcf724c9aa2f1f6307d6770beab454b0`;
    - no `v*` tag exists.

    Both `publish.txt` files record `github_actions_latest=unchanged`.
  - **Test 3, branch that may not publish:** a temporary job `ClientFlow-CRM-NoPublish-Test` built branch `ci/jenkins-no-publish-test` (same commit `6a33e85`). Build #1 was SUCCESS with 171 tests.
    - The log shows `Publishing: disabled for this branch` and `Stage "Publish" skipped due to when conditional`.
    - No credential was used: 0 matches for `docker login`, `Login Succeeded`, `stored unencrypted` or `dckr_pat`. No `publish.txt` was archived.
    - Docker Hub was unchanged: the same 6 tags and 6 digests before and after, and `jenkins-1-6a33e85` does not exist.
  - **No secrets in logs:** the logs of builds #2 and #3 have 0 matches for `stored unencrypted` and `dckr_pat`. No `docker-config*/config.json` remains anywhere in `jenkins_home`.
  - **Cleanup verified:** no local `jenkins-*` image tags, and no `clientflow-ci-jenkins-*` containers, volumes or networks.
  - **Evidence in `D:\CRM\evidence\` (outside the repository):**
    - Docker Hub snapshots: `j7-dockerhub-BEFORE-publishing-20261213-2324PKT.md`, `j7-dockerhub-AFTER-publishing-20261214.md` and `j7-dockerhub-AFTER-build3-20261214.md`;
    - Test 3 snapshots: `j7-nonpublish-BEFORE-20261214.md` and `j7-nonpublish-AFTER-20261214-1212PKT.md`;
    - Test 3 build files: `j7-test3-nonpublish-build1-{console.txt,junit.xml,pytest-output.txt,summary.md}`;
    - `j7-test3-nonpublish-build1-SHA256SUMS.txt`, which verifies all six Test 3 files (re-checked 2026-12-14: all OK).
  - **Post-test cleanup (2026-12-14):**
    - the temporary Jenkins job `ClientFlow-CRM-NoPublish-Test` was deleted through the Jenkins page;
    - the remote branch `origin/ci/jenkins-no-publish-test` was deleted;
    - the local branch `ci/jenkins-no-publish-test` was deleted with `git branch -d`, then `git fetch --prune` was run.
  - **Original job preserved:** `ClientFlow-CRM-Jenkins` `config.xml` SHA-256 is still `8fbaaf9965e018e3b07e7f1e2ce2721a767cd5aa140bf09aae7956c4ac8be0e0`. Builds #1–#3 are all SUCCESS and still present, and the next build number is 4. All three builds were started manually by the admin user.
  - **Housekeeping only (not a defect; do not delete without approval):** empty folders remain in `/var/jenkins_home/workspace`:
    - `ClientFlow-CRM-NoPublish-Test@tmp`, from the deleted test job;
    - `DockerHub-Credential-Test` and `DockerHub-Credential-Test@tmp`, from the J6 credential test.

    Each has 0 entries and no `config.json`.

### J8: Triggers (and optional extras)

- Enable Poll SCM `H/5 * * * *`. Webhook relay and GitHub commit status are **not in scope** (decisions Q2, Q6).
- **Accept when:**
  - a push to `main` starts a Jenkins build within about 5 minutes without clicking Build;
  - the build's cause shows "Started by an SCM change".
- **Approved adjustments (2026-12-14):**
  - The job keeps branch `*/ci/jenkins`, because `main` has no Jenkinsfile until `ci/jenkins` is merged. The first criterion is therefore tested as "a push to the **monitored branch** (`ci/jenkins`)".
  - Poll SCM is set in the **job page**, not in the Jenkinsfile, so the Jenkinsfile is unchanged.
  - The docs commit `1335a77` was the triggering change.
  - The resulting publication was accepted in advance.
- **Result (2026-12-14):** ✅ **Done on `ci/jenkins`.** The evidence is in `D:\CRM\evidence\`: `j8-summary.md`, with 11 files verified by `j8-SHA256SUMS.txt`.
  - **Configuration:**
    - `hudson.triggers.SCMTrigger`, spec `H/5 * * * *`, "Ignore post-commit hooks" off. Branch specifier still `*/ci/jenkins`.
    - Compared with the backup `D:\CRM\backups\ClientFlow-CRM-Jenkins-config-before-J8-20261214.xml` (sha256 `8fbaaf99…e0e0`), the only change is the 8-line trigger block.
    - New `config.xml` sha256: `9040d0cc0445f0fab3b137ae416036e4e4a1e05526b87d012b63ccfa64c5be83`. It was unchanged after build #4, so the Declarative pipeline kept the trigger set in the job page.
  - **Before the push:** the poll at 09:13:35 UTC said "already built by 3" and "No changes", and no build started.
  - **Trigger:**
    - push `6a33e85 → 1335a77` to `ci/jenkins` at **09:16:30 UTC** (GitHub activity API);
    - poll at 09:18:35 said "**Changes found**";
    - build #4 started at **09:18:44 UTC**, **2 min 14 s** after the push;
    - its cause is `SCMTriggerCause` only (console: "Started by an SCM change"), with no `UserIdCause`.
  - **Commit:** `Checking out Revision 1335a77eabefe5e5f080038b28c87efb444ad12d (refs/remotes/origin/ci/jenkins)`. The Git build data and the image revision label both match.
  - **Pipeline:** all six stages passed, and the result is SUCCESS in 314.7 s.
    - **Tests:** **171 passed** (0 failures, 0 errors, 0 skipped). The migration check passed.
    - **Smoke:** `/health` 200 `{"database":"ok","status":"ok"}`, `/login` 200 and CSS 200. The web container runs as uid 999, and PostgreSQL has no host port.
  - **Publish:**
    - `jenkins-4-1335a77` and `jenkins-latest` → `sha256:eec2a10a1d6ae5578df7af2a5a265f1e8a1a52b3bb222d599457d775d22cb5ec`, a single OCI image manifest with labels revision `1335a77…` and build `4`;
    - the digest was verified against the `docker push` output and the local `RepoDigests` (`publish.txt`), and matched by a read-only, anonymous Docker Hub check;
    - `jenkins-latest` moved from build #3's digest; `jenkins-2-6a33e85` and `jenkins-3-6a33e85` are unchanged.
  - **GitHub Actions tags unchanged:**
    - `latest` and `93a36c0…` are still `sha256:7ff75170…0e6e24`; `193d2099…` is unchanged; no `v*` tag exists;
    - no GitHub Actions run was started, because the push was not to `main`.
  - **Exactly one build:**
    - only build #4 was added, and the next build number is 5;
    - the polls at 09:23:35 and 09:28:35 UTC reported "already built by 4" and "No changes";
    - `jenkins-5-1335a77` does not exist.
  - **History preserved:** builds #1–#3 (started by a user) and #4 (started by an SCM change) are all SUCCESS.
  - **No secrets or leftovers:**
    - the console has 0 matches for `stored unencrypted`, `dckr_pat`, `Login Succeeded` and `docker login`;
    - no `docker-config*/config.json` is left in `jenkins_home`;
    - the cleanup check reported "no leftovers".
  - **Not yet done:**
    - screenshots (trigger settings, Polling Log, build #4 page, stage view);
    - re-verification on `*/main` after the merge (optional "J8b").
  - **Scope note:** J8 shows **automatic triggering by polling**. It is **not** a GitHub webhook. Whether polling satisfies the assignment's "GitHub webhook / automatic triggers" item is still an open decision (`PROJECT_TRACKER.md` §13, A/B).

### J9: Failure, recovery and evidence

- **F1:** a failing test on a temporary branch. Test fails; Build, Smoke and Publish are skipped.
- **F2:** a broken Dockerfile. Test passes; Build fails; Publish is skipped.
- **F3:** a missing or invalid credential. Publish fails before pushing anything.
- **Recovery:** restore backup #2b into a fresh volume, and check that jobs and credentials are back.
- **Accept when:**
  - every failure is visible in the stage view;
  - cleanup ran after each failure, with nothing left behind;
  - Docker Hub is unchanged by the failures;
  - the restore works;
  - `JENKINS_GUIDE.md` and the screenshots are complete.

### J10: Azure deploy stage (in the Azure phase, not now)

- **Accept when (later):** deploy by immutable tag; `/health` returns 200 on Azure; rollback is demonstrated; only one deployer runs automatically.

---

## 13. Decisions (formerly open questions; approved 2026-12-12)

| # | Question | **Approved decision** |
|---|---|---|
| Q1 | JDK 21 or JDK 25 image? | **`jenkins/jenkins:2.580.3-jdk21`** |
| Q2 | Trigger: polling only, or also a webhook through a smee.io relay? | **Poll SCM every 5 minutes.** No relay |
| Q3 | Jenkins tags in the same Docker Hub repository or a separate one? | **Same repository** `hassancontainers/clientflow-crm` |
| Q4 | Jenkins tag names? | **`jenkins-<build-number>-<sha7>`** and **`jenkins-latest`** (never used for deployment) |
| Q5 | Which system deploys to Azure automatically? | **Jenkins: manual approval only.** The automatic strategy is decided in the Azure phase |
| Q6 | GitHub commit status from Jenkins? | **Skipped** |

**Not yet aligned with `PROJECT_TRACKER.md`:** Q2 (polling, no webhook) and Q5 (Jenkins deploys only with manual approval) differ from older entries in the tracker (D-12, D-13, §7.1, §7.3). These are listed, unresolved, in `PROJECT_TRACKER.md` §13 "Outstanding Decisions Before Azure Deployment". None of them has been changed without the project owner's approval.

## 14. Main risks summary

| Risk | Impact | Mitigation |
|---|---|---|
| Docker socket = root-equivalent access | A compromised Jenkins controls all containers and shared files | Controls S1–S10 (§4.3); stop Jenkins when not in use |
| Jenkins exposed to the network or internet | Remote takeover | Bind to 127.0.0.1; no tunnels to the Jenkins page |
| Overwriting GitHub Actions tags | Broken traceability / wrong deploys | Tag ownership + enforcement regex (§9); J7 checks `latest` is unchanged after publishing |
| Overwriting a Jenkins per-build tag (e.g. job recreated, build numbers restart) | Two builds under one tag | J7 refuses to push if the per-build tag already exists on Docker Hub |
| Publishing an untested image | Broken image on Docker Hub | Publish only after Test/Build/Smoke pass; same image ID re-checked, never rebuilt |
| Overwriting `clientflow-crm:local` or port 8000 clashes | Local dev disrupted | `compose.jenkins.yaml` override, unique project names |
| Broad cleanup deletes your other data | Data loss (Ollama, etc.) | Cleanup only by label or project; never system or volume prune |
| Laptop RAM pressure | Slow or failing builds | 2 GB limit, one build at a time, close heavy apps |
| Secrets leaking in logs or volume | Token compromise | `withCredentials`, `--password-stdin`, temporary `DOCKER_CONFIG`, backups treated as secrets |
| Plugin or Jenkins vulnerabilities | Compromise | Minimal plugins, pinned LTS, check warnings before demos |
| Webhook impossible without exposure | No webhook evidence | Approved: Poll SCM every 5 minutes; Jenkins stays private (§6.2) |
| Jenkins and Actions both deploying (later) | Deployment race | One automatic deployer; manual approval for the other; immutable tags |

---

*Next step (as of 2026-12-14, after J8): plan **J9 (failure, recovery and evidence)** and wait for approval before implementing it. J10 also needs the decisions in `PROJECT_TRACKER.md` §13.*
