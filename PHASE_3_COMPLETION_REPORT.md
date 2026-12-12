# Phase 3 Completion Report — GitHub Actions CI/CD

**Date:** 2026-12-12
**Base commit:** `193d2099a83eb2a6b9eba44f7b6484aeb9b72561` (`main`, in sync with `origin/main`)
**Prepared by:** Claude Code (autonomous run). All changes are **uncommitted**, for review.

## 1. Executive summary

The complete CI/CD workflow is written:

- `.github/workflows/ci-cd.yml` has three jobs: test → build with a PostgreSQL smoke test → publish.
- `CI_CD_GUIDE.md` covers setup, tagging, troubleshooting and the failure tests.

**What was proven on this computer**

- 77 structural and security checks on the workflow passed, including the publish-guard truth table.
- Every shell step was run outside GitHub:
  - the test steps ran **171 tests, 171 passed**, and `flask db check` passed;
  - the smoke test passed against PostgreSQL 17 through `compose.yaml`;
  - image save, load and verification passed;
  - the tag computation passed;
  - the digest check passed against the real Docker Hub tags (read-only).
- These local runs found and fixed **two defects** before they could reach GitHub (section 9).

**What is still unproven**

- **GitHub Actions has not run this workflow yet**, so nothing is marked as passed on GitHub.
- No login to Docker Hub was attempted and nothing was pushed.
- The Docker Hub credentials still have to be added by you.

## 2. Sub-phase status

| Sub-phase | Status | Evidence / what remains |
|---|---|---|
| 3.2 Workflow skeleton (triggers, permissions, concurrency, guard) | **IMPLEMENTED — AWAITING GITHUB VALIDATION** | Validated locally (section 8). GitHub hasn't parsed it yet |
| 3.3 Credentials (`DOCKERHUB_TOKEN` secret, `DOCKERHUB_USERNAME` variable) | **BLOCKED — REQUIRES USER ACTION** | The workflow references them and a pre-check step is ready. You need to create the token and add both in GitHub (guide §5) |
| 3.4 / 3.5 Test job | **IMPLEMENTED — AWAITING GITHUB VALIDATION** | Steps ran locally: 171/171 passed, summary table produced, `flask db check` passed |
| 3.6 Build and smoke test | **IMPLEMENTED — AWAITING GITHUB VALIDATION** | Smoke steps passed locally with the existing image. The Buildx build-push action itself only runs on GitHub |
| 3.7 Publish job | **IMPLEMENTED — AWAITING GITHUB VALIDATION** | Load/verify, tags, credential check and digest check tested locally. Login and push are deliberately untested |
| 3.8 Documentation | **COMPLETE** | `CI_CD_GUIDE.md` covers all 14 topics |
| 3.8 Controlled failure tests F1 / F2 | **NOT STARTED** (procedures ready) | They need pushed branches and pull requests, which only you may create (guide §12) |

## 3. Files created and modified

| File | Change |
|---|---|
| `.github/workflows/ci-cd.yml` | Created (untracked). About 440 lines |
| `CI_CD_GUIDE.md` | Created (untracked) |
| `PHASE_3_COMPLETION_REPORT.md` | Created (untracked). This file |

- No tracked file was modified: `git diff` is empty.
- These are unchanged: the application code, `Dockerfile`, `compose.yaml`, `requirements.txt`, the tests and `.env`.

## 4. Architecture

```
PR → main ───────────┐
push main ───────────┼─► test ──► build + smoke ──► publish (guarded)
push tag vX.Y.Z ─────┤                                 │
manual run ──────────┘                                 ▼
                                    hassancontainers/clientflow-crm
                                    :<full SHA> + :latest   (main)
                                    :<full SHA> + :vX.Y.Z   (tags)
```

**Test job**
- Python 3.12 with pip cache, `pip install` and `pip check`.
- `pytest -v` with a JUnit report.
- A summary table, and the **test-report** artifact, both produced even when tests fail.
- `flask db upgrade` + `flask db check` on a temporary SQLite database with a generated, masked key.

**Build job**
- One Buildx build of the existing `Dockerfile`, with the GHA cache and OCI source and revision labels, loaded as `clientflow-crm:local`.
- Compose project `clientflow-ci` with random, masked credentials. The smoke sequence:
  1. PostgreSQL 17 reaches healthy.
  2. Explicit `flask db upgrade`.
  3. `flask db check` on PostgreSQL.
  4. Web reaches healthy.
  5. `/health` returns 200 with status ok.
  6. `/login` and static CSS return 200.
  7. The container runs as non-root.
  8. No host port is published for the database.
- Diagnostics print on failure, and `down --volumes` cleanup always runs.
- The image is then saved as the **docker-image** artifact, kept for 1 day.

**Publish job**
- Downloads and loads the artifact.
- Verifies that the image ID equals the tested ID **and** that the revision label equals the commit.
- Computes the tags and checks the credentials are configured.
- Logs in with `docker/login-action@v4`, then tags and pushes.
- Confirms all tags have the same registry digest and writes the summary.
- Publishing is serialised in the `dockerhub-publish` concurrency group.

**Action versions** (major tags, latest releases checked): checkout v7, setup-python v7, upload-artifact v7, download-artifact v8, setup-buildx v4, build-push v7, login v4.

## 5. Security

- The trigger is `pull_request`, never `pull_request_target`, so fork pull requests get no secrets.
- The workflow token has `contents: read` only, and no job widens it.
- Only `publish` references Docker Hub credentials, and only through `secrets.DOCKERHUB_TOKEN` and `vars.DOCKERHUB_USERNAME`. The validator confirmed that test and build reference none.
- The publish guard requires the repository to be exactly `hassanmehmood56/clientflow-crm`, plus one of: a push to `main`, a push of a `v*` tag (the tag computation then re-checks strict `vX.Y.Z` format), or a manual run on `main`.
- No `${{ }}` expressions appear inside shell scripts, which rules out script injection. GitHub context is passed through environment variables.
- `persist-credentials: false` on checkout.
- All generated credentials are random per run and masked. No secret is written to a file artifact.
- No credentials appear in the repository. I scanned the new files for token patterns and long hex strings: none found apart from the public commit SHA and image digest.
- During this work I did not read `.env` or any credential file, did not log in to Docker Hub, and did not push anything.

## 6. Test results (actual)

Run locally through the workflow's own scripts on Python 3.12.10:

- **171 passed, 0 failed, 0 errors, 0 skipped**; 22 warnings (existing deprecation warnings); 47.97 s.
- The JUnit summary table generated by the workflow script showed Total 171, Passed 171.
- `flask db upgrade` + `flask db check` on a temporary SQLite file reported "No new upgrade operations detected." The temporary file was then removed.
- The test count is read from the JUnit report, not hardcoded.

## 7. Build and smoke-test results (local simulation)

These ran with `COMPOSE_PROJECT_NAME=clientflow-ci` and the **existing** `clientflow-crm:local` image (ID `sha256:6098ff8f…`). I didn't rebuild that image because rebuilding would retag your image.

| Check | Result |
|---|---|
| PostgreSQL 17 healthy | ✅ (about 7 s) |
| `flask db upgrade` | ✅ `62e63e98cc14` → `5063a7d87517` |
| `flask db check` on PostgreSQL | ✅ no drift |
| Web container healthy | ✅ |
| `/health` | ✅ HTTP 200, `{"database":"ok","status":"ok"}` |
| `/login`, `/static/css/style.css` | ✅ HTTP 200 |
| Container user | ✅ `clientflow` (uid 999) |
| PostgreSQL host port | ✅ none published |
| Cleanup | ✅ 0 containers, volumes or networks left |
| Image save to `.tar.gz` and `image-id` output | ✅ 62 MB |

**Additional publish-side tests (local, no login or push)**

1. **Labelled image round trip.** I built a separately named test image with the workflow's labels, saved it, deleted it, then loaded and verified it. Result: same image ID and revision label equal to the commit. The test image was then deleted.
2. **Mismatched artifact.** The load step failed with a clear error.
3. **Image without the revision label.** The load step failed with a clear error.
4. **Tag computation.** `main` gives SHA + `latest`, and `v1.2.3` gives SHA + `v1.2.3`. These were rejected: `v1.2`, `v1.0.0-rc1`, a feature branch, a short SHA and an uppercase SHA.
5. **Credential pre-check.** These failed with a clear message: nothing configured, only the variable, only the token, and the wrong username. The correct configuration passed.
6. **Digest check against the real Hub tags.** `193d2099…` and `latest` both resolve to `sha256:6098ff8ff8fafe56db061fe932eab09fbcf724c9aa2f1f6307d6770beab454b0`, so the check passed. Tags with different digests were rejected, and a missing tag was rejected.

## 8. Validation results

- **Structural and security checks: 77/77 PASS.** These used a local js-yaml validator; actionlint was not installed and was not downloaded. They covered:
  - YAML parse;
  - triggers and the tag filter;
  - permissions;
  - job dependencies;
  - unique step IDs;
  - approved action versions;
  - no expressions inside scripts;
  - where the secrets and variables appear;
  - the login inputs;
  - artifact names and paths;
  - outputs wiring;
  - always-run conditions;
  - build-once / no rebuild in publish;
  - smoke-step order;
  - diagnostics and cleanup conditions;
  - masking.
- **Publish-guard truth table, 9/9 correct.** It publishes for a push to `main`, a `v1.2.3` tag and a manual run on `main`. It doesn't publish for a manual run on a branch, a same-repo PR, a fork PR, or a fork's push, tag or manual run.
- **Concurrency:** runs on `main` and tags are never cancelled; superseded PR runs are.
- `docker compose config --quiet`: OK.
- `git diff --check`: clean, and the new files have no trailing whitespace.

**Limitation:** GitHub's own expression and schema validation hasn't run yet. The first pull-request run is the real test.

### 8.1 Review corrections (after independent review)

**Tag filter.** I checked `v[0-9]+.[0-9]+.[0-9]+` against GitHub's documented filter-pattern rules:

- In GitHub's glob syntax, `[0-9]` matches one character from the range, `+` means one or more of the preceding character, and `.` is literal.
- The pattern has the same form as GitHub's own cheat-sheet example `v[12].[0-9]+.[0-9]+`, which is documented to match `v1.10.1` and `v2.0.0`.
- **The pattern is correct and unchanged.** I only added a comment in the workflow explaining it.

**Local check** with a matcher implementing the documented rules (15/15 PASS):

- It reproduced the documented example.
- `v1.0.0`, `v12.3.45` and `v0.0.1` trigger and publish.
- These neither trigger nor publish: `v1.0`, `v1.0.0-rc1`, `v1.0.0.1`, `1.0.0`, `release-1`, `v1.0.0a`, `va.b.c`, `v1x0x0`, `V1.0.0`, `v.1.0`, `v1..0` and `latest`.
- The strict shell check `^refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$` is unchanged. On its own it rejects malformed `v*` tags; the real `Compute image tags` script refused `v1.0.0-rc1`, `v1.0` and `v1.0.0.1`.

**Manual runs.** The approved behaviour is unchanged: **Run workflow** on `main` publishes the full SHA and `latest`, and on other branches publish is skipped. The workflow now has a comment on `workflow_dispatch` saying so. `CI_CD_GUIDE.md` §3 now warns explicitly that a manual run on `main` pushes an image and moves `latest`, and explains how to run without publishing.

**No behaviour changed.** The jobs, guard, security model, artifact verification and smoke sequence are identical. The validator still reports 77/77 PASS.

## 9. Defects found and fixed during local verification

1. **Database-port check always failed.** `docker compose port db 5432` prints `:0` and succeeds even when no port is published. The check now uses `docker port <container>`, whose output is empty when nothing is published. Verified locally.
2. **Digest extraction broke on the real registry.** It piped `imagetools --format '{{json .Manifest}}'` into Python, which failed. It now uses `--format '{{.Manifest.Digest}}'` with a `sha256:` format check. Verified against Docker Hub.

## 10. Publish status

**Nothing has been published.** Docker Hub still holds only the tags `193d2099…` and `latest`, with digest `sha256:6098ff8f…454b0`. Read-only queries confirmed this; they changed nothing.

The first automated publish will happen when the workflow reaches `main` and the credentials exist.

## 11. Limitations and notes

- On GitHub, the build job compiles a **new** image from the same commit. Its ID and digest will differ from today's manually built image, which is expected. After the first `main` run, `latest` will point to the CI-built image; the old SHA tag remains available.
- `/health` on PostgreSQL checks connectivity only. Migrations are proven separately by the explicit `flask db upgrade` + `flask db check` steps.
- The smoke test uses `SESSION_COOKIE_SECURE=false` (from `compose.yaml`) because it runs over plain HTTP.
- Running the smoke test locally added a few Buildx cache layers from the labelled test build. No images, containers, volumes or networks remain: the Docker state is identical to the before-snapshot.
- Jenkins tag ownership, Azure deployment and branch protection are out of scope for this phase.

## 12. Git and system state at the end of this run

- Branch `main` at `193d2099a83eb2a6b9eba44f7b6484aeb9b72561`; 0 ahead / 0 behind `origin/main`.
- Untracked: `.github/`, `CI_CD_GUIDE.md`, `PHASE_3_COMPLETION_REPORT.md`. **Nothing staged.**
- **No commit, push, merge, pull request, branch, GitHub setting or secret was created or changed.**
- `instance/clientflow.db` is unchanged (65536 bytes, same modification time).
- Docker containers, volumes, networks and images are identical to the before-snapshot. Unrelated containers (livekit, ollama, speaches) were not touched.

## 13. Remaining manual actions (yours)

1. Review the three new files.
2. In GitHub Desktop, create the branch `ci/github-actions`, commit the three files, and publish the branch.
3. Open a pull request into `main`. Confirm **Test** and **Build and smoke test** are green and **Publish** is skipped.
4. Create a Docker Hub token (Read & Write). In GitHub, add the secret `DOCKERHUB_TOKEN` and the variable `DOCKERHUB_USERNAME` = `hassancontainers` (guide §5).
5. Merge the pull request. Confirm all three jobs are green, and that the summary digest matches `docker buildx imagetools inspect` (guide §10).
6. Run failure tests F1 and F2 on temporary branches and **never merge them** (guide §12). Then close the pull requests and delete the branches (guide §13).
7. Optional: protect `main` with required checks, and restrict creation of `v*` tags.

Once steps 3, 5 and 6 succeed, sub-phases 3.2–3.7 can be relabelled **COMPLETE**.

## 14. Evidence screenshots needed

1. PR checks: Test and Build green, Publish skipped.
2. The `main` run graph with all three jobs green.
3. The run Summary tables: tests, smoke test, published tags and digest.
4. The test-report artifact.
5. The Docker Hub tags page showing the new SHA tag.
6. `imagetools inspect` output.
7. The secrets and variables page, showing **names only**.
8. F1: Test failed, later jobs skipped.
9. F2: Build failed, Publish skipped.
10. The unchanged `latest` digest before and after F1/F2.
