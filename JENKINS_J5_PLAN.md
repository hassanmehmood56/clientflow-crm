# Phase J5 — Pipeline job, CI stages only (no publish): implementation plan

Status: **PLAN. R1–R7 approved 2026-12-13; R8–R12 (§2.1) added for review.** Nothing in this file has been implemented.
Parent plan: `JENKINS_IMPLEMENTATION_PLAN.md` (§8 Jenkinsfile, §9 tags, §11 cleanup, §12 J5).
Prepared: 2026-12-13. Updated: 2026-12-13 (J4 closure results, R8–R12).

### J4 closure results (2026-12-13)

| Task | Result |
|---|---|
| Credential check, temporary job (`withCredentials`, isolated `DOCKER_CONFIG`, `--password-stdin`, `set +x`, logout, `finally` cleanup) | **FAIL**, credential ID `dockerhub-jenkins`. Docker Hub answered `unauthorized: incorrect username or password`. Cleanup worked: temporary `DOCKER_CONFIG` removed, no `config.json` left, no push or pull. The job, its workspace and its trigger script were deleted. **The credential must be corrected (you, in the Jenkins page) and re-verified before J6.** J5 itself uses no credential |
| Backup #2 | `D:\CRM\backups\jenkins-home-20261213-0051.tar.gz`, 120,691,472 bytes, SHA-256 `56b6da45…b743d` (in `.sha256`), 1,660 files, includes `credentials.xml`, `secrets/master.key`, `secrets/hudson.util.Secret`. Contains the credential **as currently stored (not working)**: make backup #2b after the fix |

---

## 0. Starting point (verified read-only, 2026-12-13)

| Item | Verified state |
|---|---|
| Jenkins | `clientflow-jenkins` running and healthy, image `clientflow-jenkins:2.580.3-2`, 127.0.0.1:8080 only, uid 1000 |
| Admin login | Form login recorded 2026-12-13 00:28 PKT (authorities: `authenticated`, password factor). Closes the open J3 item |
| Credential | One credential, system store, domain *Global* (`GLOBAL` scope): **ID `dockerhub-jenkins`**, type *Username with password*, **username `hassancontainers`** (16 characters, lowercase, no spaces/CR/LF), description "Docker Hub publishing credential for ClientFlow CRM". Secret: present **and encrypted**, value not read or shown; no plain-text password element |
| Matches plan §7? | Yes: ID, type and username match. The username is also the namespace of `hassancontainers/clientflow-crm` |
| Jobs / workspaces / builds | 0 / 0 / 0. No Docker `config.json` in `jenkins_home` |
| Backups | #1 `jenkins-home-20261213-0023.tar.gz` (before the credential); #2 `jenkins-home-20261213-0051.tar.gz` (with the credential), both in `D:\CRM\backups` |
| Tests in repository | 171 collected (`pytest --collect-only`) |
| Branch `ci/jenkins` on GitHub | **Not pushed** (exists only locally) |
| `clientflow-crm:local` | `6098ff8ff8fa` (baseline for "unchanged") |
| Local base images | `postgres:17-bookworm` present; `python:3.12-slim-trixie` **not** present (will be pulled on the first build) |

### Open J4 items (from plan §12 J4) — decide before J5

1. **J4 login test job**: no evidence it ran (no jobs, builds or workspaces exist, so it was either deleted or not done). It is the only proof the stored token actually works. *Recommendation:* run it now (temporary job, temporary `DOCKER_CONFIG`, `docker login` + `docker logout`, then delete the job), **or** accept that J6 will be the first real test.
2. **Backup #2** (after credentials): **not made yet.** Backup #1 does not contain the credential or `secrets/hudson.util.Secret`. *Recommendation:* make backup #2 before J5 changes `jenkins_home`, using the same method as backup #1.

---

## 1. Scope

**In scope**
- `Jenkinsfile` with stages **Checkout → Preflight → Test → Build image → Smoke test** and a `post` cleanup.
- `compose.jenkins.yaml`, the smoke-test override.
- Pipeline job `clientflow-crm` (Pipeline script from SCM), branch `ci/jenkins`, started **manually**.
- Updating `JENKINS_IMPLEMENTATION_PLAN.md` with the J3 results, executors = 1, and the refinements in §2.

**Out of scope (later phases)**
- Publish stage, Docker Hub login, any use of `dockerhub-jenkins` (J6). The J5 Jenkinsfile contains **no** `withCredentials`.
- Poll SCM trigger (J7), failure demonstrations (J8), Azure (J9).
- Changes to application code, `Dockerfile`, `compose.yaml`, `.dockerignore` or `.github/workflows/ci-cd.yml`.

---

## 2. Refinements to the approved design (need your approval)

| # | Change | Why |
|---|---|---|
| **R1** | **Test stage does NOT use `docker.image(...).inside()`.** Tests run in a throwaway `python:3.12-slim-trixie` container with **no mounts**. The source is copied in with `docker cp` (a `git archive` of the checked-out commit), and the JUnit report is copied out with `docker cp`. | When Jenkins runs in a container, `inside()` starts the test container with `--volumes-from <jenkins container>`. That mounts the whole **`jenkins_home` volume (with `secrets/master.key`, `hudson.util.Secret`, `credentials.xml`)** and the Docker socket path into a container that runs repository code. Test code could then read and decrypt the Docker Hub token. With no mounts it can't. |
| **R2** | Smoke Compose project named **`clientflow-ci-jenkins-<BUILD_NUMBER>`** (plan §8 had `clientflow-jenkins-<n>`). Test container: `clientflow-ci-jenkins-<n>-test`. | `clientflow-jenkins` is already Jenkins' **own** Compose project, container and network (`clientflow-jenkins_default`). A different prefix means no cleanup command or filter can ever match Jenkins itself. Matches GitHub Actions' `clientflow-ci`. |
| **R3** | **Compose guard.** Every Compose command passes `-p "$COMPOSE_PROJECT_NAME"` explicitly. A first step aborts unless it matches `^clientflow-ci-jenkins-[0-9]+$`. | Without a project name, Compose would use `name: clientflow-crm` from `compose.yaml`. `down -v` would then delete your **local** stack's `clientflow-crm_pgdata` volume. |
| **R4** | Generated smoke secrets (`SECRET_KEY`, `POSTGRES_PASSWORD`) are written to a mode-600 env file in the workspace, used with `--env-file`, and deleted in `post`. Steps that touch them start with `set +x`. | Jenkins runs `sh` steps with `-x`, which echoes commands. Non-credential variables are **not** masked automatically. |
| **R5** | The override also sets `build: !reset null`, `pull_policy: never` and `restart: "no"`. | Guarantees the smoke test uses exactly the image built in the Build stage (never a rebuild or pull), and that nothing restarts after cleanup. |
| **R6** | Smoke HTTP checks run **inside** the web container with Python `urllib` (`/health` 200 with `"status":"ok"`, `/login` 200 with a `<form`, `/static/css/style.css` 200). | No host port is published; `127.0.0.1` inside Jenkins is not the host. Same checks as GitHub Actions. |
| **R7** | The test container gets `--memory 1g --cpus 1`. Sibling containers are not covered by Jenkins' own 2 GB limit. | Keeps the PC responsive (Ollama/Speaches stay untouched). |

### 2.1 Additional refinements R8–R12 (requested 2026-12-13)

| # | Requirement | Design |
|---|---|---|
| **R8** | Failure diagnostics are captured **before** cleanup removes the smoke containers | Declarative `post` conditions run in a fixed order: `always` → … → `failure` → … → `unsuccessful` → **`cleanup` last**. So: (a) the **Smoke stage has its own** `post { unsuccessful { … } }`. It runs when the stage ends, before any pipeline-level `post`, and records `compose ps -a`, `compose logs --no-color --timestamps --tail 200`, `docker inspect` health of `web`, and `docker logs` of the test container. (b) Pipeline-level `always` only publishes JUnit and archives reports. (c) **All removal happens in pipeline-level `cleanup`**, which runs after every other `post` block. The outline in §4 had cleanup in `always` (which runs **before** `failure`); this is corrected. Diagnostics never print the env file or `docker inspect` `.Config.Env` (it would contain the generated secrets) |
| **R9** | Temporary Docker configuration removed even when login or the pipeline fails | J5 has **no** `docker login` and sets no `DOCKER_CONFIG`; any `DOCKER_CONFIG` is reserved for J6. For J6 the pattern **already proven by the J4 check** is used: path `${pwd(tmp: true)}/docker-config-${BUILD_TAG}` (in `workspace@tmp`, outside the checkout), created with mode 700, set only inside `withEnv`; login, push and logout inside `try { … } finally { sh "rm -rf …" }`. The pipeline-level `cleanup` deletes the path again (idempotent), and the Preflight stage fails if a stale `docker-config-*` exists. In the J4 check the login **failed** and the `finally` still removed the folder: verified |
| **R10** | Compose cleanup always checks the project-name guard | One Groovy helper, `smokeCompose(String args)`, is the **only** way the Jenkinsfile calls Compose. On every call it checks `COMPOSE_PROJECT_NAME ==~ /^clientflow-ci-jenkins-[0-9]+$/`, `!= 'clientflow-jenkins'`, `!= 'clientflow-crm'`, and equals `"clientflow-ci-jenkins-${BUILD_NUMBER}"`. It then runs `docker compose -p "$COMPOSE_PROJECT_NAME" -f compose.yaml -f compose.jenkins.yaml <args>`. If the guard fails **in cleanup**, it removes nothing and marks the build `FAILURE` with a clear message, instead of running a broad command |
| **R11** | The Jenkins persistent volume can never match a CI cleanup command | (a) **No prune commands** in the Jenkinsfile (`docker system/volume/image/container/network prune` are all forbidden), and no `docker volume rm` at all: smoke volumes are removed only by the guarded `compose down -v`. (b) Before `down -v`, cleanup lists the volumes labelled `com.docker.compose.project=$COMPOSE_PROJECT_NAME` and aborts the removal if any name is not `${COMPOSE_PROJECT_NAME}_*`, or equals `clientflow_jenkins_home`. (c) Preflight asserts `clientflow_jenkins_home` carries the label `com.docker.compose.project=clientflow-jenkins` (not a CI project), and that Jenkins' own container (`clientflow-jenkins`) and network (`clientflow-jenkins_default`) can't match the CI prefix `clientflow-ci-jenkins-`. (d) `docker rm -f` only for the exact name `$TEST_CONTAINER` (regex `^clientflow-ci-jenkins-[0-9]+-test$`) |
| **R12** | The original local CRM image and PostgreSQL volume remain untouched | (a) `CI_IMAGE` must match `^clientflow-crm:jenkins-[0-9]+$`. `docker image rm` is called **only** with that exact reference, never by ID and never with `-f`. (b) Preflight records the ID of `clientflow-crm:local` (if present) and the list of all volumes **not** belonging to the CI project, including `clientflow-crm_pgdata` if it exists. `cleanup` compares both afterwards and marks the build `FAILURE` if either changed. (c) The override sets `web.image: ${CI_IMAGE}` + `build: !reset null` + `pull_policy: never` (R5), so `clientflow-crm:local` is never built, tagged or pulled. (d) The project guard rejects `clientflow-crm`, so the local stack's volume `clientflow-crm_pgdata` can never be the target of `down -v` |

---

## 3. Files

| File | Action | Notes |
|---|---|---|
| `Jenkinsfile` | **New** | Declarative, ~150 lines, no secrets, no credentials |
| `compose.jenkins.yaml` | **New** | Already excluded from the image build context by `.dockerignore` (`compose*.yaml`) |
| `JENKINS_IMPLEMENTATION_PLAN.md` | Update | J3 results, executors 1, R1–R7, J4 status |
| `jenkins/*`, application code, `Dockerfile`, `compose.yaml`, `.dockerignore`, GitHub Actions | **Unchanged** | |

### 3.1 `compose.jenkins.yaml` (proposed content)

```yaml
# Override used ONLY by the Jenkins smoke test (always with
# -p clientflow-ci-jenkins-<n>). Publishes no host port and uses the image
# built by this Jenkins build, never clientflow-crm:local.
services:
  web:
    image: ${CI_IMAGE:?CI_IMAGE must be set by the Jenkinsfile}
    build: !reset null
    pull_policy: never
    ports: !reset []
    restart: "no"
  db:
    restart: "no"
```

---

## 4. Jenkinsfile design (outline, not the final code)

```groovy
pipeline {
  agent any                                   // built-in node, 1 executor
  options {
    disableConcurrentBuilds()
    timeout(time: 30, unit: 'MINUTES')
    buildDiscarder(logRotator(numToKeepStr: '15', artifactNumToKeepStr: '5'))
    timestamps()
    skipDefaultCheckout(false)
  }
  environment {
    CI_IMAGE             = "clientflow-crm:jenkins-${BUILD_NUMBER}"
    COMPOSE_PROJECT_NAME = "clientflow-ci-jenkins-${BUILD_NUMBER}"
    TEST_CONTAINER       = "clientflow-ci-jenkins-${BUILD_NUMBER}-test"
    PY_IMAGE             = 'python:3.12-slim-trixie'   // same base as Dockerfile
  }
  stages {
    Checkout   // checkout scm; SHA must match ^[0-9a-f]{40}$; record SHORT_SHA
    Preflight  // project-name guard (R3); docker version / compose version /
               // buildx version; `docker info` reachable; df -h of jenkins_home;
               // refuse if CI_IMAGE or the project already exist
    Test       // R1: docker create --name $TEST_CONTAINER --user 1000:1000
               //     --memory 1g --cpus 1 -e HOME=/tmp $PY_IMAGE sh -c '<script>'
               //   git archive HEAD | docker cp - $TEST_CONTAINER:/src  (no .git)
               //   docker start -a $TEST_CONTAINER   → venv in /tmp, pip install,
               //     pip check, pytest -v -ra --junitxml=/tmp/reports/junit.xml
               //     -o junit_family=xunit2, then flask db upgrade + flask db check
               //     on a /tmp SQLite with a generated SECRET_KEY
               //   docker cp $TEST_CONTAINER:/tmp/reports reports/ (also on failure)
    Build      // docker build -t $CI_IMAGE
               //   --label org.opencontainers.image.revision=$GIT_COMMIT
               //   --label org.clientflow.ci=jenkins .     ; record image ID
    Smoke      // R4 env file → compose -p $P -f compose.yaml -f compose.jenkins.yaml:
               //   config --quiet; up -d --wait db; run --rm --no-deps web flask db upgrade;
               //   run --rm --no-deps web flask db check; up -d --no-build --wait web;
               //   exec -T web python -c <urllib checks R6>; id -u ≠ 0, id -un = clientflow;
               //   docker port <db container> is empty
  }
  // Smoke stage additionally has its own
  //   post { unsuccessful { smokeCompose('ps -a'); smokeCompose('logs --no-color
  //          --timestamps --tail 200'); health of web; docker logs $TEST_CONTAINER } }
  // so diagnostics are captured while the containers still exist (R8).
  post {
    always    { junit allowEmptyResults: true, testResults: 'reports/junit.xml'
                archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true }
    success   { currentBuild.description = "<sha7> · image <id12> · 171 tests" }
    cleanup   {                                  // runs LAST, after every other post block
                smokeCompose('down -v --remove-orphans')   // guarded (R10, R11b)
                docker rm -f <exact $TEST_CONTAINER>       // regex-checked (R11d)
                docker image rm <exact $CI_IMAGE>          // regex-checked, no -f (R12a)
                rm env file
                verify: clientflow-crm:local ID + non-CI volume list unchanged (R12b)
                verify: no clientflow-ci-jenkins-<n> container/volume/network left
                cleanWs() }
  }
}
```

Notes
- **Publish is absent**, not just skipped. J6 adds it, guarded by `GIT_BRANCH == 'origin/main'`. In a plain (non-multibranch) Pipeline job `when { branch 'main' }` never matches, because `BRANCH_NAME` is unset.
- No `docker login` anywhere. Pulls (`python`, `postgres` already local) use Docker Desktop's existing sign-in.
- No path from your Windows folders or the local repository is mounted anywhere. Jenkins clones from GitHub.

---

## 5. Job configuration (you create it in the Jenkins page in step J5-4)

| Field | Value |
|---|---|
| New Item | `clientflow-crm`, type **Pipeline** |
| Description | ClientFlow CRM CI (Jenkins) |
| Build triggers | **none** (Poll SCM comes in J7) |
| Definition | Pipeline script from SCM → Git |
| Repository URL | `https://github.com/hassanmehmood56/clientflow-crm.git` |
| Credentials | **- none -** (public repository) |
| Branch specifier | `*/ci/jenkins` (changes to `*/main` in J6) |
| Script path | `Jenkinsfile` |
| Lightweight checkout | on |

---

## 6. Execution steps and approval points

| Step | Who | What | Approval |
|---|---|---|---|
| J5-0 | You / Claude | Decide the two open J4 items (§0); if agreed, J4 login test + backup #2 | **Your decision** |
| J5-1 | Claude | Write `Jenkinsfile` and `compose.jenkins.yaml`; update the main plan | After you approve this plan |
| J5-2 | Claude | Local validation without Jenkins changes: `docker compose -p clientflow-ci-jenkins-0 -f compose.yaml -f compose.jenkins.yaml config` with dummy values (shows no ports, the CI image, no build); dry-run the Test script in a throwaway container against the local checkout (tests only, no Jenkins, no secrets), then clean up; Groovy syntax review | — |
| J5-3 | Claude → you | Report; independent review | **Review** |
| J5-4 | You | Commit (approved message) and **push `ci/jenkins`** with GitHub Desktop. Pushing this branch does **not** start GitHub Actions (it triggers only on push to `main`, `v*` tags and pull requests to `main`) | **Commit + push approval** |
| J5-5 | You | Create the job (§5) and click **Build Now** | — |
| J5-6 | Claude | Read-only verification (§7) from the build record, `docker` state and `gh run list` | — |
| J5-7 | Claude | J5 report; stop before J6 | **Review** |

---

## 7. Acceptance criteria

| # | Check | How it's verified |
|---|---|---|
| A1 | Manual build #1 passes all five stages | Stage view, build result `SUCCESS` |
| A2 | JUnit shows **171** tests, 0 failures, 0 errors | Test result page / `junit.xml` |
| A3 | `flask db check` on SQLite (Test) and PostgreSQL 17 (Smoke): no drift | Console log |
| A4 | Smoke: `/health` 200 + `"status":"ok"`, `/login` 200 with form, CSS 200, web uid ≠ 0 and user `clientflow`, db has no host port | Console log |
| A5 | Afterwards: **no** `clientflow-ci-jenkins-*` containers, volumes or networks; **no** `clientflow-crm:jenkins-*` image | `docker ps -a`, `docker volume ls`, `docker network ls`, `docker images` |
| A6 | `clientflow-crm:local` still `6098ff8ff8fa`; Jenkins' own container, volume and network untouched; Ollama/Speaches/LiveKit unchanged | Before/after snapshot |
| A7 | No secret in the console log (smoke values, token); no Docker `config.json` in `jenkins_home` | Log scan, file check |
| A8 | Test container had **no mounts** | `docker inspect` during a build, or the logged `docker create` line |
| A9 | GitHub Actions unaffected: no new workflow run caused by the push of `ci/jenkins` | `gh run list` before/after |
| A10 | Jenkins healthy afterwards, still uid 1000, 127.0.0.1 only | Same checks as J3 |
| A11 | Cleanup runs after diagnostics (R8): the Jenkinsfile has removal **only** in pipeline `cleanup` and Smoke diagnostics in a stage-level `post` | Code review; J8 failure demo F1/F2 shows the logs in the console |
| A12 | Every Compose call goes through the guarded helper; the Jenkinsfile contains no `prune`, no `docker volume rm`, no `image rm -f` (R10–R12) | `grep` of the Jenkinsfile in the J5 report |
| A13 | `clientflow_jenkins_home` and (if present) `clientflow-crm_pgdata` unchanged; `clientflow-crm:local` ID unchanged | Pipeline's own check (R12b) + before/after snapshot |

---

## 8. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Repository code runs with access to the Docker socket (via Jenkins' own `sh` steps) | Inherent to the approved Option A. Only your own branch is built, there is no trigger in J5, and the test code itself runs in a mount-free container (R1) |
| Compose acts on the wrong project (local stack data) | R2 + R3 guard; explicit `-p` everywhere; `down -v` only on the guarded name |
| Port 8000 clash with your local app | Override publishes no ports |
| First build slow (pull `python:3.12-slim-trixie`, pip downloads) | Expected once. C: has ~24 GB free, D: 253 GB |
| Memory pressure (Jenkins 2 GB + test 1 GB + PostgreSQL + web) | R7 limits; Ollama/Speaches are stopped; stop Jenkins after J5 |
| Leftovers after a failed or aborted build | `post { always }` cleanup by exact names; the verification checks for leftovers; manual cleanup commands go in the J5 report |
| `sh -x` echoes generated values | R4 (`set +x`, env file) |
| Plan/implementation drift | The main plan is updated in J5-1 |

---

## 9. Decisions

1. ~~Approve R1–R7~~: **approved 2026-12-13.**
2. ~~J4 open items~~: done 2026-12-13. Login check **FAIL** (credential to be fixed before J6); backup #2 made.
3. Approve **R8–R12** (§2.1).
4. Approve that J5-4 will need a commit and a push of `ci/jenkins` (you do it, after review).
5. Credential fix: re-enter the Docker Hub token in Jenkins (you), then re-run the same temporary check and make backup #2b. This can happen before or after J5, but **must** happen before J6.
