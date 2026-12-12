# Jenkins Implementation Plan: ClientFlow CRM

**Status:** APPROVED. On branch `ci/jenkins` (uncommitted): J0–J3 done; J4 partly done (credential stored, authentication check **failed**, to be fixed before J6); J5 files written and validated locally (2026-12-13), Jenkins job not yet created. Per-phase results are recorded in §12; J5 details and refinements R1–R12 are in `JENKINS_J5_PLAN.md`.
**Date:** 2026-12-12
**Scope:** University semester project (Cloud Computing / DevOps), Jenkins milestone.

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
| `dockerhub-jenkins` | Username with password | Username `hassancontainers` + a **new, dedicated Docker Hub PAT** `jenkins-clientflow` (Read & Write). **Not** the GitHub Actions token | J4 |
| ~~`github-status-token`~~ | — | **Not created**: commit status skipped (Q6) | — |
| `azure-sp-clientflow` | Azure Service Principal (Azure Credentials plugin) or 3× Secret text (client ID, secret, tenant) + subscription ID | Service principal limited to the ClientFlow resource group / web app | Azure phase only |

**Handling in the pipeline:**
- Use `withCredentials([usernamePassword(credentialsId: 'dockerhub-jenkins', ...)])`.
- Inside it:
  1. Create a temporary `DOCKER_CONFIG` folder inside the workspace.
  2. `echo "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin`.
  3. Push.
  4. `docker logout`.
  5. Delete the temporary folder in `post { always }`.
- That way the token is never stored in `~/.docker/config.json` in the Jenkins volume. Jenkins masks the bound values in logs.
- A pasted value can carry a trailing line break, as the GitHub variable did. Paste carefully. The pipeline also checks the username format before logging in.

**Rotation and revocation:** delete the token in Docker Hub or GitHub, then update the credential in Jenkins. A separate token per system (Actions vs Jenkins) means revoking one doesn't break the other.

---

## 8. Jenkinsfile architecture

Declarative pipeline, stored in Git, mirroring the GitHub Actions stages so the two can be compared in the report.

```
Checkout ─► Preflight ─► Test ─► Build image ─► Smoke test ─► Publish ─► (Deploy: future)
                                                              main only     manual approval
post { always: junit, compose down -v, remove CI image, delete DOCKER_CONFIG, cleanWs }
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
- **As implemented in J5 (`Jenkinsfile`):** see `JENKINS_J5_PLAN.md` R1–R12. Key differences from the table below: the Test stage uses a mount-free container (R1); diagnostics are collected in the Smoke stage's own `post`, and all removal happens in pipeline-level `post { cleanup }` (R8); Publish is not present until J6.

| Stage | What it does | Pass condition |
|---|---|---|
| **Checkout** | `checkout scm`; record `GIT_COMMIT` and the short 7-character SHA | Commit SHA is 40 hex characters |
| **Preflight** | `docker version`, `docker compose version`; confirm the Docker Hub tag rules (§9); show disk free | Docker reachable |
| **Test** | ~~Runs in `agent { docker { … } }` with `--volumes-from`~~ **Replaced (R1):** a throwaway `python:3.12-slim-trixie` container with **no mounts**, uid 1000, 1 GB / 1 CPU; source copied in with `git archive | docker cp`, report copied out. Steps: create a venv in `/tmp`; `pip install -r requirements.txt`; `pytest -v --junitxml=reports/junit.xml`; `flask db upgrade` + `flask db check` on a temporary SQLite file with a generated `SECRET_KEY` | All tests pass, no migration drift. The JUnit report is published even on failure |
| **Build image** | `docker build -t $CI_IMAGE --label org.opencontainers.image.revision=$GIT_COMMIT --label org.clientflow.ci=jenkins .` | Image builds. Its ID is recorded |
| **Smoke test** | `docker compose -f compose.yaml -f compose.jenkins.yaml`, with temporary random credentials. Sequence: db up `--wait` → `run --rm web flask db upgrade` → `flask db check` → web up `--no-build --wait` → checks **inside** the web container with Python `urllib`: `/health` returns 200 with `"status":"ok"`, `/login` returns 200 → `id -u` ≠ 0 → db has no published port | Same checks as GitHub Actions |
| **Publish** | `when { branch 'main' }` (plus `expression` on the repository URL). Tag the **same image ID** (no rebuild), push the Jenkins tags (§9), read the digest back with `docker buildx imagetools inspect`, check that all tags share it, record image/commit/tags/digest in the build description | Push succeeds, digests match |
| **Deploy** | **Not in this milestone.** Added in the Azure phase (§10), behind `input` approval | — |
| `post` | `always`: `junit`, `docker compose down -v --remove-orphans`, `docker image rm $CI_IMAGE` plus its pushed tags, delete `DOCKER_CONFIG`, `cleanWs()`. `failure`: `docker compose ps -a` and `logs --tail 200` | Nothing left behind (§11) |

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
| CI images | `docker image rm` of the build's own tags; periodically `docker image prune -f --filter label=org.clientflow.ci=jenkins` | `docker system prune`, `docker image prune -a` without the label filter |
| Workspaces | `cleanWs()` after each build | — |
| Build history | Keep 15 builds, artifacts for 5 | — |
| Build cache | Optional manual `docker builder prune --filter until=168h`, shown to you first | Automatic cache wipes |
| Docker Hub `jenkins-*` tags | Optional manual cleanup in the Docker Hub UI at semester end | Deleting GitHub Actions tags |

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

- You create a Docker Hub PAT `jenkins-clientflow` (Read & Write) and add the credential `dockerhub-jenkins` in the Jenkins page.
- **Accept when:**
  - the credential is listed by **ID only**;
  - a temporary test job that only runs `docker login` + `docker logout` with a temporary `DOCKER_CONFIG` succeeds;
  - the console shows `****` and no token;
  - no `config.json` with auth is left in `jenkins_home`;
  - the test job is deleted;
  - backup #2 is made.
- **Result (2026-12-13):** ⚠️ Partly done. Credential `dockerhub-jenkins` stored (username `hassancontainers`, secret encrypted). Temporary login check: **FAIL** (`unauthorized: incorrect username or password`); cleanup worked (temporary `DOCKER_CONFIG` removed, no `config.json`, no push or pull); test job deleted. Backup #2: `jenkins-home-20261213-0051.tar.gz`. **Open:** you re-enter a valid token, the check is re-run, backup #2b is made — required before J6.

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
- **Status (2026-12-13):** J5-1/J5-2 done: `Jenkinsfile` and `compose.jenkins.yaml` written and validated locally (Compose config, Test-stage dry run in a mount-free container, declarative syntax check by Jenkins' own parser). Waiting for review, then commit/push of `ci/jenkins` and job creation (J5-4/J5-5).

### J6: Publish stage

- Enable Publish for `main` only. Review, then merge `ci/jenkins` to `main` through a pull request (GitHub Actions runs on it as usual).
- **Accept when:**
  - Jenkins builds `main` and pushes `jenkins-<n>-<sha7>` and `jenkins-latest`;
  - the digests match;
  - Docker Hub's `latest`, `<sha>` and `v*` tags are **unchanged**, comparing digests before and after;
  - a build on a non-`main` branch skips Publish.

### J7: Triggers (and optional extras)

- Enable Poll SCM `H/5 * * * *`. Webhook relay and GitHub commit status are **not in scope** (decisions Q2, Q6).
- **Accept when:**
  - a push to `main` starts a Jenkins build within about 5 minutes without clicking Build;
  - the build's cause shows "Started by an SCM change".

### J8: Failure, recovery and evidence

- **F1:** a failing test on a temporary branch. Test fails; Build, Smoke and Publish are skipped.
- **F2:** a broken Dockerfile. Test passes; Build fails; Publish is skipped.
- **F3:** a missing or invalid credential. Publish fails before pushing anything.
- **Recovery:** restore backup #2 into a fresh volume, and check that jobs and credentials are back.
- **Accept when:**
  - every failure is visible in the stage view;
  - cleanup ran after each failure, with nothing left behind;
  - Docker Hub is unchanged by the failures;
  - the restore works;
  - `JENKINS_GUIDE.md` and the screenshots are complete.

### J9: Azure deploy stage (in the Azure phase, not now)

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

## 14. Main risks summary

| Risk | Impact | Mitigation |
|---|---|---|
| Docker socket = root-equivalent access | A compromised Jenkins controls all containers and shared files | Controls S1–S10 (§4.3); stop Jenkins when not in use |
| Jenkins exposed to the network or internet | Remote takeover | Bind to 127.0.0.1; no tunnels to the Jenkins page |
| Overwriting GitHub Actions tags | Broken traceability / wrong deploys | Tag ownership + enforcement regex (§9) |
| Overwriting `clientflow-crm:local` or port 8000 clashes | Local dev disrupted | `compose.jenkins.yaml` override, unique project names |
| Broad cleanup deletes your other data | Data loss (Ollama, etc.) | Cleanup only by label or project; never system or volume prune |
| Laptop RAM pressure | Slow or failing builds | 2 GB limit, one build at a time, close heavy apps |
| Secrets leaking in logs or volume | Token compromise | `withCredentials`, `--password-stdin`, temporary `DOCKER_CONFIG`, backups treated as secrets |
| Plugin or Jenkins vulnerabilities | Compromise | Minimal plugins, pinned LTS, check warnings before demos |
| Webhook impossible without exposure | No webhook evidence | Approved: Poll SCM every 5 minutes; Jenkins stays private (§6.2) |
| Jenkins and Actions both deploying (later) | Deployment race | One automatic deployer; manual approval for the other; immutable tags |

---

*Next step after approval: Phase J0, then J1 (custom image files), each with a report before moving on.*
