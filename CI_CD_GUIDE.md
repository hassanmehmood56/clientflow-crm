# CI/CD Guide — GitHub Actions for ClientFlow CRM

Workflow file: [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml)
Docker Hub image: [`hassancontainers/clientflow-crm`](https://hub.docker.com/r/hassancontainers/clientflow-crm/tags)

## 1. What GitHub Actions does in this project

Every pull request into `main`, every push to `main` and every `vX.Y.Z`
release tag automatically:

1. installs the Python dependencies and runs the **full pytest suite**;
2. checks that the **database migrations match the models** (`flask db check`);
3. **builds the Docker image** from the existing `Dockerfile`;
4. **smoke-tests that image against PostgreSQL 17** using the existing `compose.yaml`;
5. for pushes to `main`, release tags and manual runs on `main` only,
   **publishes that exact image to Docker Hub**, tagged with the full commit SHA.

A pull request never publishes anything. A manual **Run workflow** on `main`
does publish (see section 3). Azure deployment and Jenkins are
separate, later phases.

## 2. Workflow architecture

```
              ┌──────────┐     ┌────────────────────────┐     ┌───────────────────┐
 trigger ───► │   test   │ ──► │ build (+ smoke test)   │ ──► │ publish           │
              │ pytest,  │     │ Dockerfile → image,    │     │ (main / vX.Y.Z    │
              │ db check │     │ compose + PostgreSQL 17│     │  only) Docker Hub │
              └──────────┘     │ save image artifact    │     └───────────────────┘
                               └────────────────────────┘
```

- `build` runs only if `test` passed; `publish` runs only if `build` passed
  **and** the publish guard allows it (section 3).
- The image is built **once**. `publish` downloads the saved image and
  verifies its ID and commit label before pushing. It never rebuilds.
- Runner: GitHub-hosted `ubuntu-24.04`. Token permission: `contents: read` only.

## 3. Workflow triggers

| Event | test | build + smoke test | publish | Docker Hub tags |
|---|---|---|---|---|
| Pull request into `main` (including forks) | ✅ | ✅ | ⛔ skipped | none |
| Push to `main` (including merging a PR) | ✅ | ✅ | ✅ | `<full SHA>`, `latest` |
| Push of tag `vX.Y.Z` (e.g. `v1.0.0`) | ✅ | ✅ | ✅ | `<full SHA>`, `vX.Y.Z` (`latest` unchanged) |
| Manual run (**Run workflow**) on `main` | ✅ | ✅ | ✅ | `<full SHA>`, `latest` |
| Manual run on another branch | ✅ | ✅ | ⛔ skipped | none |
| Anything in a fork of the repository | ✅ | ✅ | ⛔ skipped | none |

- The publish guard requires the repository to be exactly
  `hassanmehmood56/clientflow-crm`.
- **Manual runs on `main` publish.** Go to **Actions → CI/CD → Run
  workflow**, choose branch `main` and click the green button. That runs
  all three jobs and, if they pass, **pushes a new image to Docker Hub
  and moves `latest`**. It's the same as a push to `main`. Use it on
  purpose, for example to republish after adding credentials. To run only
  test and build without publishing, choose any other branch in the
  **Use workflow from** list.
- Release tags use GitHub's filter pattern `v[0-9]+.[0-9]+.[0-9]+`. This
  is GitHub's glob syntax, not a regex:
  - `[0-9]` matches one digit;
  - `+` repeats it one or more times;
  - `.` is a literal dot.

  So `v1.0.0` and `v12.3.45` trigger the workflow, while `v1.0`,
  `v1.0.0-rc1`, `1.0.0` and `release-1` don't. As a second safeguard, the
  publish job re-checks the tag against the strict regex
  `^refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$` and refuses to push anything else.
  Release tags must be created only by an authorized maintainer.
- Every push to `main` runs the full pipeline, documentation-only changes included.
- A newer run cancels an older one on the same pull request. Runs on `main`
  and on tags are never cancelled. Publishing is serialised, so two runs
  can't move `latest` at the same time.

## 4. The three jobs

| Job | Responsibilities | Key outputs |
|---|---|---|
| **Test** | Check out the code (token not persisted); set up Python 3.12 with pip caching; `pip install -r requirements.txt` and `pip check`; `pytest -v` with a JUnit report; a results table in the run summary; upload the **test-report** artifact (also when tests fail); `flask db upgrade` + `flask db check` on a throwaway SQLite database with a generated, masked `SECRET_KEY` | Test count, the `test-report` artifact |
| **Build and smoke test** | Docker Buildx build of the existing `Dockerfile`, with the GitHub Actions cache, loaded as `clientflow-crm:local` (the image name `compose.yaml` uses). The smoke test runs as the Compose project `clientflow-ci` with random, masked credentials (sequence below). Diagnostics print on failure, and cleanup (`docker compose down --volumes`) **always** runs. Then the tested image is saved as the **docker-image** artifact (1-day retention) | The `image-id` output and the `docker-image` artifact |
| **Publish to Docker Hub** | Download and `docker load` the artifact. Verify that the loaded image ID equals the build job's tested ID and that the image's `org.opencontainers.image.revision` label equals the commit. Compute the tags. Check the credentials are configured, then log in with `docker/login-action`. `docker tag` + `docker push`. Ask Docker Hub for each tag's digest, confirm they're identical, and write the summary | Docker Hub tags and digest, shown in the run summary |

The smoke-test sequence:

1. Start PostgreSQL 17 and wait for its health check.
2. `flask db upgrade` in a one-off web container.
3. `flask db check` against PostgreSQL.
4. Start `web` and wait for the container health check.
5. `/health` must return 200 with `"status":"ok"`.
6. `/login` and `/static/css/style.css` must return 200.
7. The container must run as `clientflow` (non-root).
8. PostgreSQL must have **no** host port published.

## 5. Configure the Docker Hub secret and variable (browser)

Do this once, **after** the first pull-request run is green (section 13, step 4).

**A. Create a dedicated Docker Hub access token**

Don't reuse the token you use for `docker login` on your computer.

1. Sign in at https://hub.docker.com → your avatar → **Account settings** → **Personal access tokens** → **Generate new token**.
2. Description: `github-actions-clientflow`. Expiration: your choice, e.g. 90 days. **Access permissions: Read & Write.**
3. Click **Generate** and copy the token. Docker Hub shows it only once, and you should never paste it into chat, files or commits.

**B. Add it to GitHub**

1. Open https://github.com/hassanmehmood56/clientflow-crm → **Settings** → **Secrets and variables** → **Actions**.
2. **Secrets** tab → **New repository secret**. Name: `DOCKERHUB_TOKEN`; value: the token. Click **Add secret**.
3. **Variables** tab → **New repository variable**. Name: `DOCKERHUB_USERNAME`; value: `hassancontainers`. Click **Add variable**.

The username is a variable, not a secret, because it isn't sensitive. It
appears in logs, which makes troubleshooting easier.

## 6. How Docker Hub authentication works

- Only the **publish** job references `secrets.DOCKERHUB_TOKEN` and
  `vars.DOCKERHUB_USERNAME`. The test and build jobs reference none.
- GitHub doesn't give secrets to workflows triggered by pull requests from
  forks. The workflow uses `pull_request`, never `pull_request_target`.
  Combined with the publish guard, pull-request code can never reach the token.
- A **Check Docker Hub credentials are configured** step fails early with a
  clear message if the secret or variable is missing, or if the username
  doesn't match the image namespace `hassancontainers`.
- `docker/login-action` performs the login, and the token is masked in all
  logs. The action logs out automatically when the job ends.
- To revoke access, delete the token in Docker Hub. To rotate it, generate a
  new token and update the `DOCKERHUB_TOKEN` secret.

## 7. How images are tagged

| Tag | When | Purpose |
|---|---|---|
| `hassancontainers/clientflow-crm:<40-character commit SHA>` | Every publish | Exact traceability and rollback |
| `hassancontainers/clientflow-crm:latest` | Push or manual run on `main` | The newest `main` build |
| `hassancontainers/clientflow-crm:vX.Y.Z` | Release tag push | A named release. `latest` is **not** moved |

- GitHub Actions owns these three tag families. Jenkins will use its own
  tags, or only verify existing ones; that's decided in the Jenkins phase so
  the two never overwrite each other.
- Older SHA tags stay on Docker Hub, so any previous build can be redeployed.

## 8. How to inspect workflow runs

1. Open the repository's **Actions** tab, then **CI/CD**, and click a run.
2. The graph shows **Test → Build and smoke test → Publish to Docker Hub**:
   - green: passed;
   - red: failed;
   - grey: skipped. Publish is always skipped on pull requests.
3. Click a job to see its steps. Expand a step to read its log.
4. The run's **Summary** page shows:
   - the test results table;
   - the smoke-test table;
   - after a publish, the image, commit, tags, digest and Docker Hub link.
5. On a pull request, the same checks appear at the bottom of the PR page.

## 9. How to download test artifacts

On the run's **Summary** page, scroll to **Artifacts**:

- **test-report** contains `junit.xml` and `pytest-output.txt`. It's kept for 14 days.
- **docker-image** is the saved image used internally by publish, kept for
  1 day. You don't normally need it.

## 10. How to inspect the image digest

1. Read the digest in the run summary.
2. Confirm Docker Hub serves the same digest. This queries the registry and
   doesn't download the image:

   ```powershell
   docker buildx imagetools inspect hassancontainers/clientflow-crm:<commit-sha>
   ```

   ```powershell
   docker buildx imagetools inspect hassancontainers/clientflow-crm:latest
   ```

3. The `Digest:` line must equal the summary's digest. On Docker Hub, the
   tag list at https://hub.docker.com/r/hassancontainers/clientflow-crm/tags
   shows the same value.
4. Optionally, repeat the isolated pull-and-run test from the Docker phase,
   pinning `@<digest>`.

## 11. Troubleshooting

| Symptom (step) | Likely cause and fix |
|---|---|
| **Run pytest** fails | A real test failure. Read the log or download **test-report**, fix the code, push again |
| **Install dependencies** fails | A package version couldn't be installed, or `pip check` found a conflict. Check `requirements.txt` |
| **Check migrations match the models** fails | Models changed without a migration. Locally run `flask db migrate -m "..."`, review it, and commit it |
| **Build image** fails | A `Dockerfile` error. The log shows the failing instruction |
| **Start PostgreSQL** times out | Rare runner or Docker Hub pull problem. Re-run the job |
| **Run database migrations** / **Check migrations against PostgreSQL** fails | A migration doesn't work on PostgreSQL. The log shows the SQL error |
| **Start the web container** times out, or **Smoke-test** fails | Open **Show diagnostics on failure** for container status, logs and health-check output |
| **Check Docker Hub credentials are configured** fails | The secret or variable is missing, or misspelled (section 5) |
| **Log in to Docker Hub** fails (`unauthorized`) | The token is wrong, expired or revoked, or lacks **Write** access. Create a new token and update the secret |
| **Tag and push** fails (`denied`) | The token isn't for the `hassancontainers` account, or has read-only scope |
| **Load the image and verify** fails | The artifact doesn't match the tested image. Re-run the whole workflow, not only the publish job |
| Publish shows **skipped** | Expected for pull requests, other branches, forks and non-`vX.Y.Z` tags |

## 12. Controlled failure tests

Run these **after** the workflow is merged into `main` (section 13). They use
temporary branches and pull requests that are **never merged**.

Pull-request runs can't publish, so Docker Hub is guaranteed unchanged. You
confirm that by comparing the `latest` digest before and after.

Record the current digest first:

```powershell
docker buildx imagetools inspect hassancontainers/clientflow-crm:latest
```

### F1 — Test failure

```powershell
git switch main
```

```powershell
git pull
```

```powershell
git switch -c test/f1-failing-test
```

```powershell
Set-Content -Encoding utf8 tests/test_ci_failure_demo.py 'def test_intentional_ci_failure_f1():', '    assert False, "Intentional failure for CI demonstration (F1) - do not merge"'
```

```powershell
git add tests/test_ci_failure_demo.py
```

```powershell
git commit -m "test: intentional CI failure demo (F1) - DO NOT MERGE"
```

```powershell
git push -u origin test/f1-failing-test
```

On GitHub, open a pull request into `main` titled **[DO NOT MERGE] F1 – test failure demo**.

**Expected:**
- **Test** fails at *Run pytest*.
- **Build and smoke test** and **Publish to Docker Hub** are skipped.
- The summary shows 1 failed test.
- **test-report** is still uploaded.
- The `latest` digest is unchanged.

### F2 — Docker build failure

```powershell
git switch main
```

```powershell
git switch -c test/f2-build-failure
```

Edit `Dockerfile` and add this line directly after the line `COPY migrations/ ./migrations/`:

```dockerfile
RUN echo "Intentional build failure for CI demonstration (F2)" && exit 1
```

```powershell
git add Dockerfile
```

```powershell
git commit -m "test: intentional Docker build failure demo (F2) - DO NOT MERGE"
```

```powershell
git push -u origin test/f2-build-failure
```

Open a pull request into `main` titled **[DO NOT MERGE] F2 – build failure demo**.

**Expected:**
- **Test** passes.
- **Build and smoke test** fails at *Build image*.
- **Publish** is skipped.
- The `latest` digest is unchanged.

### Optional F3 — Missing credentials

If you merge the workflow **before** adding the secret and variable, the
`main` run's **Publish** job fails at *Check Docker Hub credentials are
configured*, and nothing is pushed. Adding them and re-running the job then
publishes normally.

## 13. Rollout and restoring normal behaviour

**First-time rollout**

1. In GitHub Desktop, create the branch `ci/github-actions`. Uncommitted
   files move with you. Commit `.github/workflows/ci-cd.yml`, `CI_CD_GUIDE.md`
   and `PHASE_3_COMPLETION_REPORT.md`.
2. **Publish branch**, then open a pull request `ci/github-actions` → `main`.
3. Wait for the PR run. **Test** and **Build and smoke test** should be
   green and **Publish** skipped. This is the first real proof that GitHub
   accepts the workflow.
4. Add `DOCKERHUB_TOKEN` and `DOCKERHUB_USERNAME` (section 5).
5. Merge the pull request. The `main` run publishes `<merge-commit SHA>` and
   `latest`. Verify the digest (section 10).
   - `latest` now points to the CI-built image.
   - The old manually published `193d2099…` tag stays available.
6. Run F1 and F2 (section 12).

**After each failure test**

1. On the pull request, click **Close pull request**. **Do not merge.**
2. Click **Delete branch**.
3. Clean up locally:

   ```powershell
   git switch main
   ```

   ```powershell
   git branch -D test/f1-failing-test
   ```

   ```powershell
   git branch -D test/f2-build-failure
   ```

4. `main` never contained the broken changes, so nothing else needs
   reverting. Confirm the latest `main` run is still green and the `latest`
   digest is unchanged.

**Recommended GitHub settings** (optional, done by a maintainer in the browser):

- **Branch protection for `main`:** Settings → Branches → Add rule. Require
  pull requests, and require the status checks **Test** and **Build and
  smoke test**.
- **Release tags only by maintainers:** Settings → Rules → Rulesets → New
  tag ruleset. Target `v*`, restrict creations to admins/maintainers.
- Create the first release with `git tag v1.0.0`, then `git push origin v1.0.0`.

## 14. Evidence to collect for the assignment

1. The workflow file in the repository: `.github/workflows/ci-cd.yml`.
2. The pull-request page showing green **Test** and **Build and smoke test** checks.
3. The run graph showing **Publish to Docker Hub** skipped on the PR.
4. The `main` run with all three jobs green.
5. The run **Summary**: test results table, smoke-test table and the
   *Published to Docker Hub* table (tags and digest).
6. The **test-report** artifact listed on the run page.
7. Docker Hub's tag list showing the new SHA tag and `latest`, with the digest.
8. `docker buildx imagetools inspect` output matching the summary digest.
9. GitHub **Settings → Secrets and variables → Actions** with the secret
   **name only** and the variable. Never capture a token value.
10. F1: the failed **Test** job, skipped later jobs, and the failed test in the summary.
11. F2: passed **Test**, failed **Build** at the Dockerfile step, skipped **Publish**.
12. The unchanged `latest` digest before and after F1/F2.
13. *(Optional)* A release-tag run publishing `vX.Y.Z`.
