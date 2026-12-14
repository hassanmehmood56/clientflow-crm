// ClientFlow CRM -- Jenkins pipeline (J5 CI stages + J7 Docker Hub publishing).
//
//   Checkout -> Preflight -> Test -> Build image -> Smoke test -> Publish
//
// Design (JENKINS_IMPLEMENTATION_PLAN.md S8/S9 and J7, JENKINS_J5_PLAN.md R1-R12):
// - Mirrors .github/workflows/ci-cd.yml (same requirements.txt, pytest,
//   flask db check, Dockerfile, compose.yaml and smoke checks); neither
//   system depends on the other.
// - J7 Publish: only for origin/main and origin/ci/jenkins, only after
//   Test, Build and Smoke passed. Pushes the already-tested image (never
//   rebuilt) as hassancontainers/clientflow-crm:jenkins-<n>-<sha7> and
//   :jenkins-latest. Never pushes GitHub Actions tags (latest, 40-char SHA,
//   v*), never overwrites an existing per-build tag. The credential
//   dockerhub-jenkins is bound only around `docker login --password-stdin`,
//   inside a per-build temporary DOCKER_CONFIG that is logged out and
//   deleted on success and failure.
// - Builds use --provenance=false --sbom=false (same as GitHub Actions):
//   one single-platform image manifest, no attestation entries.
// - R1: tests run in a throwaway python container with NO mounts (no
//   jenkins_home, no Docker socket). Source goes in with `git archive |
//   docker cp`, the JUnit report comes out with `docker cp`.
// - R2/R3/R10: every Compose call goes through smokeCompose(), which
//   re-checks the per-build project name clientflow-ci-jenkins-<n> first.
// - R4: generated smoke-test secrets live only in a mode-600 env file
//   outside the checkout; shell steps run without `set -x`.
// - R8: the Smoke stage collects diagnostics in its own post block, before
//   anything is removed; ALL removal happens in the pipeline-level
//   `cleanup` block, which Jenkins runs after every other post block.
// - R11/R12: no prune commands, no `docker volume rm`, no `image rm -f`;
//   removal only by exact, regex-checked names. Jenkins' own volume, the
//   local clientflow-crm:local image, every pre-existing local tag of the
//   Docker Hub repository and every pre-existing volume are verified
//   untouched at the end of each build.

pipeline {
    agent any

    options {
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        timeout(time: 30, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '15', artifactNumToKeepStr: '5'))
        timestamps()
    }

    environment {
        // Per-build names. Never a GitHub Actions tag, never clientflow-crm:local.
        CI_IMAGE             = "clientflow-crm:jenkins-${BUILD_NUMBER}"
        COMPOSE_PROJECT_NAME = "clientflow-ci-jenkins-${BUILD_NUMBER}"
        TEST_CONTAINER       = "clientflow-ci-jenkins-${BUILD_NUMBER}-test"
        // Same Python base as the application Dockerfile.
        PY_IMAGE             = 'python:3.12-slim-trixie'
        // J7 publishing target. Jenkins owns only the jenkins-* tag family.
        PUBLISH_REPO         = 'hassancontainers/clientflow-crm'
        PUBLISH_NAMESPACE    = 'hassancontainers'
        PUBLISH_LATEST_TAG   = 'jenkins-latest'
    }

    stages {
        stage('Checkout') {
            steps {
                script {
                    def scmVars = checkout scm
                    env.GIT_COMMIT = scmVars.GIT_COMMIT
                    env.GIT_BRANCH = scmVars.GIT_BRANCH ?: ''
                    if (!(env.GIT_COMMIT ?: '').matches('[0-9a-f]{40}')) {
                        error("Checkout did not produce a full 40-character commit SHA")
                    }
                    env.SHORT_SHA = env.GIT_COMMIT.substring(0, 7)
                    env.PUBLISH_TAG = "jenkins-${env.BUILD_NUMBER}-${env.SHORT_SHA}".toString()
                    env.PUBLISH_ENABLED = publishBranchAllowed() ? 'true' : 'false'
                    bashStep('''
test "$(git rev-parse HEAD)" = "$GIT_COMMIT"
echo "Branch: ${GIT_BRANCH:-unknown}"
git log -1 --format='Commit:  %H%nSubject: %s%nDate:    %cI'
if [ "$PUBLISH_ENABLED" = true ]; then
  echo "Publishing: enabled for this branch ($PUBLISH_REPO:$PUBLISH_TAG + $PUBLISH_LATEST_TAG, after all checks pass)"
else
  echo "Publishing: disabled for this branch (only origin/main and origin/ci/jenkins publish)"
fi
''')
                }
            }
        }

        stage('Preflight') {
            steps {
                script {
                    assertCiNames()
                    ensureCiPaths()
                    if (env.PUBLISH_ENABLED == 'true') {
                        assertPublishNames()
                    }
                }
                bashStep('''
echo "== Tools"
docker version --format 'Docker CLI {{.Client.Version}} -> engine {{.Server.Version}}'
docker compose version
docker buildx version
echo "== Disk (workspace)"
df -h "$WORKSPACE" | tail -1
echo "== Per-build names: project=$COMPOSE_PROJECT_NAME image=$CI_IMAGE test=$TEST_CONTAINER"

# R11c: Jenkins' own resources can never match the CI prefix.
for own in clientflow-jenkins clientflow-jenkins_default clientflow_jenkins_home; do
  case "$own" in clientflow-ci-jenkins-*) echo "Jenkins resource $own matches the CI prefix"; exit 1;; esac
done
if docker volume inspect clientflow_jenkins_home >/dev/null 2>&1; then
  owner=$(docker volume inspect -f '{{index .Labels "com.docker.compose.project"}}' clientflow_jenkins_home)
  if [ "$owner" != "clientflow-jenkins" ]; then
    echo "clientflow_jenkins_home belongs to Compose project '$owner', expected clientflow-jenkins"; exit 1
  fi
  echo "Jenkins data volume clientflow_jenkins_home: project clientflow-jenkins (not a CI project)"
fi

# R9: no stale temporary Docker configuration from an earlier build.
if ls -d "$CI_TMP"/docker-config-* >/dev/null 2>&1; then
  echo "Stale temporary DOCKER_CONFIG found in $CI_TMP"; exit 1
fi

# Nothing may already exist under this build's names.
if docker image inspect "$CI_IMAGE" >/dev/null 2>&1; then echo "$CI_IMAGE already exists"; exit 1; fi
if docker container inspect "$TEST_CONTAINER" >/dev/null 2>&1; then echo "$TEST_CONTAINER already exists"; exit 1; fi
existing=$( {
  docker ps -aq --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME"
  docker volume ls -q --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME"
  docker network ls -q --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME"
} )
if [ -n "$existing" ]; then echo "Compose project $COMPOSE_PROJECT_NAME already has resources"; exit 1; fi

# J7: Jenkins never moves or removes a local tag it did not create, so the
# local publish tags must not exist yet (fail early, before the tests run).
if [ "$PUBLISH_ENABLED" = true ]; then
  for ref in "$PUBLISH_REPO:$PUBLISH_TAG" "$PUBLISH_REPO:$PUBLISH_LATEST_TAG"; do
    if docker image inspect "$ref" >/dev/null 2>&1; then
      echo "Local tag $ref already exists (image $(docker image inspect -f '{{.Id}}' "$ref" | cut -c1-19))."
      echo "Jenkins will not move or remove a tag it did not create. Remove that local tag manually, then re-run."
      exit 1
    fi
  done
fi

# R12b: baseline of what must survive this build, including every local tag
# of the Docker Hub repository that existed before it (e.g. :latest).
{
  echo "local_image=$(docker image inspect -f '{{.Id}}' clientflow-crm:local 2>/dev/null || echo absent)"
  docker volume ls -q | sort | sed 's/^/volume=/'
  for ref in $(docker images --format '{{.Repository}}:{{.Tag}}' "$PUBLISH_REPO" | grep -v ':<none>$' | sort); do
    echo "repo_tag=$ref $(docker image inspect -f '{{.Id}}' "$ref")"
  done
} > "$BASELINE_FILE"
echo "Baseline: clientflow-crm:local=$(sed -n 's/^local_image=//p' "$BASELINE_FILE" | cut -c1-19), $(grep -c '^volume=' "$BASELINE_FILE" || true) pre-existing volume(s), $(grep -c '^repo_tag=' "$BASELINE_FILE" || true) local $PUBLISH_REPO tag(s)"
''')
            }
        }

        stage('Test') {
            steps {
                script {
                    writeFile file: '.jenkins-ci/run-tests.sh', text: testScript()
                    bashStep('''
rm -rf reports && mkdir -p reports
echo "+ docker create --name $TEST_CONTAINER (no mounts, uid 1000, 1 GB RAM, 1 CPU) $PY_IMAGE"
docker create --name "$TEST_CONTAINER" \
  --label org.clientflow.ci=jenkins --label "org.clientflow.jenkins.build=$BUILD_NUMBER" \
  --user 1000:1000 --memory 1g --memory-swap 1g --cpus 1 --pids-limit 512 \
  --cap-drop ALL --security-opt no-new-privileges:true \
  -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONUNBUFFERED=1 \
  -e PIP_DISABLE_PIP_VERSION_CHECK=1 -e PIP_NO_CACHE_DIR=1 \
  "$PY_IMAGE" bash /tmp/run-tests.sh >/dev/null

# R1: verify isolation BEFORE any repository code runs.
mounts=$(docker inspect -f '{{len .Mounts}}' "$TEST_CONTAINER")
binds=$(docker inspect -f '{{json .HostConfig.Binds}}' "$TEST_CONTAINER")
vfrom=$(docker inspect -f '{{json .HostConfig.VolumesFrom}}' "$TEST_CONTAINER")
priv=$(docker inspect -f '{{.HostConfig.Privileged}}' "$TEST_CONTAINER")
echo "Isolation: mounts=$mounts binds=$binds volumesFrom=$vfrom privileged=$priv"
if [ "$mounts" != "0" ] || [ "$binds" != "null" ] || [ "$vfrom" != "null" ] || [ "$priv" != "false" ]; then
  echo "Test container is not isolated -- refusing to run tests"; exit 1
fi

# Source = the checked-out commit only (no .git, no untracked files).
git archive --format=tar --prefix=src/ "$GIT_COMMIT" | docker cp - "$TEST_CONTAINER:/tmp"
docker cp .jenkins-ci/run-tests.sh "$TEST_CONTAINER:/tmp/run-tests.sh"
''')
                    try {
                        bashStep('docker start --attach "$TEST_CONTAINER"')
                    } finally {
                        // Copy the report out even when tests fail (JUnit is published in post).
                        bashStep('docker cp "$TEST_CONTAINER:/tmp/reports/." reports/ 2>/dev/null || echo "No test reports to copy"; ls -l reports')
                    }
                }
            }
            post {
                unsuccessful {
                    script {
                        try {
                            bashStep('docker inspect -f "Test container: status={{.State.Status}} exit={{.State.ExitCode}} oomKilled={{.State.OOMKilled}}" "$TEST_CONTAINER" 2>/dev/null || echo "Test container was not created"')
                        } catch (err) {
                            echo "Diagnostics failed: ${err}"
                        }
                    }
                }
            }
        }

        stage('Build image') {
            steps {
                bashStep('''
echo "+ docker build --provenance=false --sbom=false -t $CI_IMAGE ."
# No provenance/SBOM attestations: a single image manifest, as GitHub Actions
# builds it (provenance: false, sbom: false). The tested image is the one
# that Publish pushes, so these flags belong here, not in Publish.
docker build --progress=plain \
  --provenance=false --sbom=false \
  --label "org.opencontainers.image.revision=$GIT_COMMIT" \
  --label "org.opencontainers.image.source=https://github.com/hassanmehmood56/clientflow-crm" \
  --label org.clientflow.ci=jenkins \
  --label "org.clientflow.jenkins.build=$BUILD_NUMBER" \
  -t "$CI_IMAGE" .
rev=$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$CI_IMAGE")
if [ "$rev" != "$GIT_COMMIT" ]; then echo "Image revision label $rev does not match $GIT_COMMIT"; exit 1; fi
docker image inspect -f 'Built {{.Id}} user={{.Config.User}}' "$CI_IMAGE"
''')
                script {
                    env.CI_IMAGE_ID = bashOut('docker image inspect -f "{{.Id}}" "$CI_IMAGE"')
                }
            }
        }

        stage('Smoke test') {
            steps {
                script {
                    // R4: one-run random values in a mode-600 file outside the
                    // checkout; bashStep never traces commands, values are never echoed.
                    bashStep('''
umask 077
rnd() { head -c "$1" /dev/urandom | od -An -tx1 | tr -dc '0-9a-f'; }
{
  echo "SECRET_KEY=$(rnd 32)"
  echo "POSTGRES_PASSWORD=$(rnd 24)"
  echo "POSTGRES_USER=ci_user"
  echo "POSTGRES_DB=ci_crm"
  echo "CI_IMAGE=$CI_IMAGE"
} > "$SMOKE_ENV_FILE"
chmod 600 "$SMOKE_ENV_FILE"
echo "Smoke env file created (mode $(stat -c %a "$SMOKE_ENV_FILE"); values not shown)"
''')
                    smokeCompose('config --quiet')
                    smokeCompose('up --detach --wait --wait-timeout 120 db')
                    smokeCompose('run --rm --no-deps web flask db upgrade')
                    smokeCompose('run --rm --no-deps web flask db check')
                    smokeCompose('up --detach --no-build --wait --wait-timeout 180 web')
                    smokeCompose('ps')

                    // R6: HTTP checks inside the web container (no host port).
                    smokeCompose("exec -T web python - <<'PY'\n" + smokeChecksPy() + "PY")

                    def uid = smokeComposeOut('exec -T web id -u')
                    def user = smokeComposeOut('exec -T web id -un')
                    echo "Web container user: ${user} (uid ${uid})"
                    if (uid == '0') { error('Web container runs as root') }
                    if (user != 'clientflow') { error("Unexpected web container user '${user}'") }

                    def dbId = smokeComposeOut('ps -q db')
                    if (!dbId.matches('[0-9a-f]{12,64}')) { error('Could not identify the db container') }
                    withEnv(["DB_CONTAINER=${dbId}"]) {
                        def dbPorts = bashOut('docker port "$DB_CONTAINER" || true')
                        if (dbPorts) { error("PostgreSQL port is published to the host: ${dbPorts}") }
                    }
                    echo 'PostgreSQL has no published host port. Smoke test passed.'
                }
            }
            post {
                unsuccessful {
                    // R8: runs when this stage ends -- before the pipeline-level
                    // cleanup removes anything. Never prints the env file or .Config.Env.
                    script {
                        echo 'Smoke test failed: collecting diagnostics before cleanup'
                        try { smokeCompose('ps --all') } catch (err) { echo "Diagnostics (ps) failed: ${err}" }
                        try { smokeCompose('logs --no-color --timestamps --tail 200') } catch (err) { echo "Diagnostics (logs) failed: ${err}" }
                        try {
                            def webId = smokeComposeOut('ps -aq web')
                            if (webId.matches('[0-9a-f]{12,64}')) {
                                withEnv(["WEB_CONTAINER=${webId}"]) {
                                    bashStep('docker inspect -f "Web health: {{json .State.Health}}" "$WEB_CONTAINER"')
                                }
                            }
                        } catch (err) { echo "Diagnostics (health) failed: ${err}" }
                    }
                }
            }
        }

        // J7. Declarative skips this stage automatically when any earlier
        // stage failed, so an image that did not pass Test, Build and Smoke
        // can never reach it; the steps re-check that anyway.
        stage('Publish') {
            when {
                expression {
                    if (publishBranchAllowed()) { return true }
                    echo "Publish skipped: branch '${env.GIT_BRANCH}' may not publish (allowed: origin/main, origin/ci/jenkins)"
                    return false
                }
            }
            options {
                timeout(time: 15, unit: 'MINUTES')
            }
            steps {
                script { publishImage() }
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'reports/junit.xml'
            archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true
        }
        success {
            script {
                def tests = bashOut('grep -o \'tests="[0-9]*"\' reports/junit.xml | head -1 | tr -dc 0-9 || true')
                def imageId = env.CI_IMAGE_ID ? env.CI_IMAGE_ID.substring(7, 19) : 'unknown'
                def published = env.PUBLISHED_DIGEST ?
                    "published ${env.PUBLISH_TAG} + ${env.PUBLISH_LATEST_TAG} (${env.PUBLISHED_DIGEST.substring(0, 19)})" :
                    "not published (branch ${env.GIT_BRANCH})"
                currentBuild.description = "${env.SHORT_SHA} | image ${imageId} | ${tests} tests passed | ${published}"
            }
        }
        cleanup {
            // Runs LAST, after always/success/failure/unsuccessful (R8).
            script { ciCleanup() }
        }
    }
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

// Shell steps run under bash with errexit/pipefail and WITHOUT `set -x`
// (a shebang line stops Jenkins from adding -x), so nothing is traced.
def bashStep(String body) {
    sh(script: '#!/bin/bash\nset -euo pipefail\n' + body)
}

def bashOut(String body) {
    return sh(script: '#!/bin/bash\nset -euo pipefail\n' + body, returnStdout: true).trim()
}

// R3/R10: per-build names must be exactly what this build expects, and can
// never be Jenkins' own project or the local application's project.
def assertCiNames() {
    def b = env.BUILD_NUMBER
    def p = env.COMPOSE_PROJECT_NAME ?: ''
    if (!p.matches('clientflow-ci-jenkins-[0-9]+') || p == 'clientflow-jenkins' || p == 'clientflow-crm' ||
            p != "clientflow-ci-jenkins-${b}".toString()) {
        error("Project-name guard: refusing to use Compose project '${p}'")
    }
    def t = env.TEST_CONTAINER ?: ''
    if (!t.matches('clientflow-ci-jenkins-[0-9]+-test') || t != "${p}-test".toString()) {
        error("Name guard: unexpected test container name '${t}'")
    }
    def i = env.CI_IMAGE ?: ''
    if (!i.matches('clientflow-crm:jenkins-[0-9]+') || i != "clientflow-crm:jenkins-${b}".toString()) {
        error("Name guard: unexpected CI image name '${i}'")
    }
}

// Temporary paths live in <workspace>@tmp, outside the checkout.
def ensureCiPaths() {
    if (!env.CI_TMP) {
        def t = pwd(tmp: true)
        env.CI_TMP = t
        env.SMOKE_ENV_FILE = "${t}/smoke-${env.BUILD_TAG}.env".toString()
        env.BASELINE_FILE = "${t}/baseline-${env.BUILD_TAG}.txt".toString()
        // J7 (R9): per-build temporary Docker client configuration, created
        // only by Publish (mkdir without -p, so always fresh) and removed by
        // Publish and again by ciCleanup().
        env.DOCKER_CONFIG_TMP = "${t}/docker-config-${env.BUILD_TAG}".toString()
    }
}

// J7 publishing branch policy (approved, temporary): main and ci/jenkins only.
// GIT_BRANCH comes from `checkout scm`, e.g. origin/ci/jenkins.
def publishBranchAllowed() {
    def b = env.GIT_BRANCH ?: ''
    return b == 'origin/main' || b == 'origin/ci/jenkins' || b == 'origin/j9/f3-credential-failure' // J9 F3a P1: temporary branch only, never merge
}

// J7 tag guard (plan S9): exactly this repository, exactly this build's tag,
// and never a GitHub Actions tag family (latest, 40-character SHA, v*).
def assertPublishNames() {
    if (env.PUBLISH_REPO != 'hassancontainers/clientflow-crm' || env.PUBLISH_NAMESPACE != 'hassancontainers') {
        error("Publish guard: unexpected repository '${env.PUBLISH_REPO}'")
    }
    def sha = env.GIT_COMMIT ?: ''
    if (!sha.matches('[0-9a-f]{40}')) {
        error('Publish guard: the checked-out commit SHA is unknown')
    }
    def t = env.PUBLISH_TAG ?: ''
    if (!t.matches('jenkins-[0-9]+-[0-9a-f]{7}') ||
            t != "jenkins-${env.BUILD_NUMBER}-${sha.substring(0, 7)}".toString()) {
        error("Publish guard: unexpected per-build tag '${t}'")
    }
    if (env.PUBLISH_LATEST_TAG != 'jenkins-latest') {
        error("Publish guard: unexpected moving tag '${env.PUBLISH_LATEST_TAG}'")
    }
    for (x in [t, env.PUBLISH_LATEST_TAG]) {
        if (x == 'latest' || x.matches('[0-9a-f]{40}') || x.startsWith('v')) {
            error("Publish guard: '${x}' belongs to GitHub Actions; Jenkins never pushes it")
        }
    }
}

// J7 Publish. Pushes the image that passed Test and Smoke; never rebuilds.
def publishImage() {
    // Defence in depth: the `when` gate and declarative stage skipping
    // already guarantee these. Checked again before any credential is used.
    if (!publishBranchAllowed()) {
        error("PUBLISH REFUSED: branch '${env.GIT_BRANCH}' may not publish")
    }
    if (currentBuild.currentResult != 'SUCCESS') {
        error("PUBLISH REFUSED: build result is ${currentBuild.currentResult}, not SUCCESS")
    }
    assertCiNames()
    assertPublishNames()
    ensureCiPaths()
    if (!(env.CI_IMAGE_ID ?: '').matches('sha256:[0-9a-f]{64}')) {
        error('PUBLISH REFUSED: the ID of the tested image is unknown')
    }

    // 1. Tag the tested image twice; both tags must be exactly that image.
    bashStep(publishLocalTagScript())

    def failure = null
    try {
        withEnv(["DOCKER_CONFIG=${env.DOCKER_CONFIG_TMP}"]) {
            // 2. The token exists only inside this one step (masked by Jenkins).
            withCredentials([usernamePassword(credentialsId: 'dockerhub-j9-missing', // J9 F3a P2: ID that does not exist
                    usernameVariable: 'DH_USER', passwordVariable: 'DH_TOKEN')]) {
                bashStep(publishLoginScript())
            }
            // 3. Existence check, push, digest verification (temporary login only).
            error('J9 F3a: push step removed on this temporary branch') // J9 F3a P3: replaces the only publishPushScript() call
        }
        def digest = bashOut("sed -n 's/^manifest_digest=//p' reports/publish.txt")
        if (!digest.matches('sha256:[0-9a-f]{64}')) {
            error('PUBLISH FAILED: no verified manifest digest was recorded')
        }
        env.PUBLISHED_DIGEST = digest
    } catch (err) {
        failure = err
    }

    // 4. Success or failure: log out and delete the temporary authentication data.
    def removed = true
    try {
        withEnv(["DOCKER_CONFIG=${env.DOCKER_CONFIG_TMP}"]) {
            bashStep(publishLogoutScript())
        }
    } catch (err) {
        removed = false
        echo "Temporary Docker Hub login could not be removed here (ciCleanup retries): ${err}"
    }
    if (failure) { throw failure }
    if (!removed) { error('Temporary Docker Hub authentication data was not removed') }
}

def publishLocalTagScript() {
    return '''
src=$(docker image inspect -f '{{.Id}}' "$CI_IMAGE" 2>/dev/null) || { echo "PUBLISH REFUSED: the tested image $CI_IMAGE is missing"; exit 1; }
if [ "$src" != "$CI_IMAGE_ID" ]; then
  echo "PUBLISH REFUSED: $CI_IMAGE is now $src, but the image that passed the tests is $CI_IMAGE_ID"; exit 1
fi
rev=$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$CI_IMAGE")
bld=$(docker image inspect -f '{{index .Config.Labels "org.clientflow.jenkins.build"}}' "$CI_IMAGE")
if [ "$rev" != "$GIT_COMMIT" ] || [ "$bld" != "$BUILD_NUMBER" ]; then
  echo "PUBLISH REFUSED: image labels (revision $rev, build $bld) do not match commit $GIT_COMMIT, build $BUILD_NUMBER"; exit 1
fi
B="$PUBLISH_REPO:$PUBLISH_TAG"; L="$PUBLISH_REPO:$PUBLISH_LATEST_TAG"
for ref in "$B" "$L"; do
  if docker image inspect "$ref" >/dev/null 2>&1; then
    echo "PUBLISH REFUSED: local tag $ref already exists; Jenkins does not move tags it did not create"; exit 1
  fi
done
for ref in "$B" "$L"; do
  echo "+ docker tag $CI_IMAGE $ref"
  docker tag "$CI_IMAGE" "$ref"
done
for ref in "$B" "$L"; do
  id=$(docker image inspect -f '{{.Id}}' "$ref")
  if [ "$id" != "$CI_IMAGE_ID" ]; then
    echo "PUBLISH REFUSED: $ref is $id, expected the tested image $CI_IMAGE_ID"; exit 1
  fi
done
echo "Local tags verified: $B and $L -> $CI_IMAGE_ID (the image that passed Test and Smoke; not rebuilt)"
'''
}

// Runs inside withCredentials. No tracing (bashStep has no -x; `set +x` is
// explicit as well); the token goes to docker only through stdin.
def publishLoginScript() {
    return '''
set +x
case "$DOCKER_CONFIG" in */docker-config-jenkins-*) ;; *) echo "PUBLISH REFUSED: unexpected DOCKER_CONFIG path"; exit 1;; esac
umask 077
mkdir -m 700 "$DOCKER_CONFIG"
if [ "$DH_USER" != "$PUBLISH_NAMESPACE" ]; then
  echo "PUBLISH REFUSED: the dockerhub-jenkins username is not the repository namespace $PUBLISH_NAMESPACE (nothing was pushed)"; exit 1
fi
if ! login_out=$(printf '%s' "$DH_TOKEN" | docker login --username "$DH_USER" --password-stdin 2>&1); then
  echo "Docker Hub login FAILED (nothing was pushed):"
  printf '%s\\n' "$login_out" | grep -vi 'stored unencrypted' | sed 's/^/  /' || true
  exit 1
fi
echo "Docker Hub login: OK (temporary DOCKER_CONFIG, mode $(stat -c %a "$DOCKER_CONFIG"))"
'''
}

// Runs after withCredentials has ended: the token is no longer in the
// environment; the temporary DOCKER_CONFIG carries the login.
def publishPushScript() {
    return '''
R="$PUBLISH_REPO"; T="$PUBLISH_TAG"; L="$PUBLISH_LATEST_TAG"
fail() { echo "PUBLISH FAILED: $*"; exit 1; }
inspect() { docker buildx imagetools inspect "$1" --format "$2"; }
is_digest() { [[ "$1" =~ ^sha256:[0-9a-f]{64}$ ]]; }
case "$DOCKER_CONFIG" in */docker-config-jenkins-*) ;; *) fail "unexpected DOCKER_CONFIG path";; esac
test -f "$DOCKER_CONFIG/config.json" || fail "not logged in through the temporary DOCKER_CONFIG"

# a) Never overwrite a per-build tag: it must not exist on Docker Hub yet.
if out=$(inspect "$R:$T" '{{.Manifest.Digest}}' 2>&1); then
  fail "$R:$T already exists on Docker Hub ($out). Per-build tags are never overwritten; nothing was pushed."
fi
case "$out" in
  *": not found"*) echo "Docker Hub: $R:$T does not exist yet (OK)";;
  *) printf '%s\\n' "$out" | sed 's/^/  /'; fail "could not confirm that $R:$T is absent (see above); nothing was pushed.";;
esac

# b) GitHub Actions' moving tag, recorded to prove Jenkins leaves it alone.
#    Mandatory: without a valid baseline digest nothing is pushed.
gha_before=$(inspect "$R:latest" '{{.Manifest.Digest}}') || fail "cannot read the digest of GitHub Actions tag $R:latest before publishing (see above); nothing was pushed."
is_digest "$gha_before" || fail "GitHub Actions tag $R:latest returned an invalid digest before publishing: '$gha_before'; nothing was pushed."
echo "GitHub Actions tag $R:latest before publishing: $gha_before"

# c) docker push; keeps the manifest digest that the push itself reports.
push_tag() {
  echo "+ docker push $1"
  local log
  if ! log=$(docker push "$1" 2>&1); then printf '%s\\n' "$log"; fail "docker push $1 failed"; fi
  printf '%s\\n' "$log"
  pushed=$(printf '%s\\n' "$log" | grep -oE 'digest: sha256:[0-9a-f]{64}' | tail -1 | cut -d' ' -f2 || true)
}

# d) Per-build tag first (it never moves).
push_tag "$R:$T"; pushed_T="$pushed"
d1=$(inspect "$R:$T" '{{.Manifest.Digest}}') || fail "cannot read $R:$T back from Docker Hub"
is_digest "$d1" || fail "Docker Hub returned an invalid manifest digest for $R:$T: '$d1'"
mt=$(inspect "$R:$T" '{{.Manifest.MediaType}}') || fail "cannot read the manifest media type of $R:$T"
case "$mt" in
  application/vnd.oci.image.manifest.v1+json|application/vnd.docker.distribution.manifest.v2+json) ;;
  *) fail "$R:$T is '$mt'; expected a single image manifest (provenance/SBOM disabled)";;
esac
rev=$(inspect "$R:$T" '{{index .Image.Config.Labels "org.opencontainers.image.revision"}}') || fail "cannot read the image labels of $R:$T"
[ "$rev" = "$GIT_COMMIT" ] || fail "$R:$T has revision label '$rev', expected $GIT_COMMIT"

# e) Manifest digest vs. the pushing side (push output and/or the local
#    image's RepoDigests) -- never vs. the local image ID.
src=""
if [ -n "$pushed_T" ]; then
  [ "$pushed_T" = "$d1" ] || fail "docker push reported $pushed_T, but Docker Hub serves $d1 for $R:$T"
  src="docker push output"
fi
repo_digests=$(docker image inspect -f '{{range .RepoDigests}}{{println .}}{{end}}' "$CI_IMAGE" | sed 's#^docker.io/##' | grep -F "$R@" || true)
if [ -n "$repo_digests" ]; then
  printf '%s\\n' "$repo_digests" | grep -qxF "$R@$d1" || fail "local RepoDigests ($(echo $repo_digests)) do not include $R@$d1"
  src="${src:+$src + }local RepoDigests"
fi
[ -n "$src" ] || fail "no pushing-side manifest digest to compare with $d1 (push output and RepoDigests both empty)"
echo "Verified $R:$T -> $d1 ($mt, revision $GIT_COMMIT; matches $src)"
if [ "$d1" = "$CI_IMAGE_ID" ]; then same=equal; else same=different; fi
echo "Note: the local image ID is $same to the manifest digest (informational only, not used for verification)"

# f) Moving tag: same image, so it must serve the same manifest digest.
push_tag "$R:$L"; pushed_L="$pushed"
d2=$(inspect "$R:$L" '{{.Manifest.Digest}}') || fail "cannot read $R:$L back from Docker Hub"
is_digest "$d2" || fail "Docker Hub returned an invalid manifest digest for $R:$L: '$d2'"
[ "$d2" = "$d1" ] || fail "$R:$L serves $d2, but $R:$T serves $d1"
if [ -n "$pushed_L" ] && [ "$pushed_L" != "$d1" ]; then fail "docker push reported $pushed_L for $R:$L, expected $d1"; fi
d1_again=$(inspect "$R:$T" '{{.Manifest.Digest}}') || fail "cannot re-read $R:$T"
[ "$d1_again" = "$d1" ] || fail "$R:$T changed during publishing ($d1 -> $d1_again)"
echo "Verified $R:$L -> $d2 (same manifest as $R:$T)"

# g) GitHub Actions' tag unchanged (always checked; no success without it).
gha_after=$(inspect "$R:latest" '{{.Manifest.Digest}}') || fail "cannot re-read GitHub Actions tag $R:latest after publishing"
is_digest "$gha_after" || fail "GitHub Actions tag $R:latest returned an invalid digest after publishing: '$gha_after'"
[ "$gha_after" = "$gha_before" ] || fail "GitHub Actions tag $R:latest changed during publishing ($gha_before -> $gha_after)"
gha_note="unchanged $gha_before"
echo "GitHub Actions tag $R:latest: $gha_note"

mkdir -p reports
{
  echo "repository=$R"
  echo "build_tag=$T"
  echo "moving_tag=$L"
  echo "manifest_digest=$d1"
  echo "media_type=$mt"
  echo "revision=$GIT_COMMIT"
  echo "branch=$GIT_BRANCH"
  echo "jenkins_build=$BUILD_NUMBER"
  echo "local_image_id=$CI_IMAGE_ID"
  echo "digest_verified_against=$src"
  echo "github_actions_latest=$gha_note"
} > reports/publish.txt
echo "PUBLISHED: $R:$T and $R:$L -> $d1"
'''
}

def publishLogoutScript() {
    return '''
set +x
case "$DOCKER_CONFIG" in */docker-config-jenkins-*) ;; *) echo "Unexpected DOCKER_CONFIG path; not removing it"; exit 1;; esac
if [ -d "$DOCKER_CONFIG" ]; then
  docker logout >/dev/null 2>&1 || true
  rm -rf "$DOCKER_CONFIG"
fi
if [ -e "$DOCKER_CONFIG" ]; then echo "TEMPORARY DOCKER_CONFIG STILL PRESENT: $DOCKER_CONFIG"; exit 1; fi
echo "Docker Hub: logged out; temporary DOCKER_CONFIG removed"
'''
}

// The ONLY way this pipeline calls Docker Compose (R10).
def smokeCompose(String args) {
    assertCiNames()
    ensureCiPaths()
    def shown = args.tokenize('\n')[0].replace('"', '')
    bashStep('echo "+ docker compose -p $COMPOSE_PROJECT_NAME ' + shown + '"\n' + composeCmd() + args)
}

def smokeComposeOut(String args) {
    assertCiNames()
    ensureCiPaths()
    return bashOut(composeCmd() + args)
}

def composeCmd() {
    return 'docker compose --env-file "$SMOKE_ENV_FILE" -p "$COMPOSE_PROJECT_NAME" -f compose.yaml -f compose.jenkins.yaml '
}

// Guarded cleanup (R10-R12). Every part runs even if an earlier one fails;
// any problem marks the build FAILURE.
def ciCleanup() {
    def problems = []
    try {
        assertCiNames()
    } catch (err) {
        echo "CLEANUP REFUSED -- name guard failed, nothing was removed: ${err}"
        currentBuild.result = 'FAILURE'
        return
    }
    ensureCiPaths()

    // 1. Smoke stack: only if it exists, only volumes of this project (R11b).
    try {
        def state = bashOut('''
P="$COMPOSE_PROJECT_NAME"
for v in $(docker volume ls -q --filter "label=com.docker.compose.project=$P"); do
  case "$v" in
    clientflow_jenkins_home) echo "REFUSED: Jenkins data volume carries CI project label $P" >&2; exit 3;;
    "${P}"_*) ;;
    *) echo "REFUSED: unexpected volume '$v' in project $P" >&2; exit 3;;
  esac
done
n=$( { docker ps -aq --filter "label=com.docker.compose.project=$P"
       docker volume ls -q --filter "label=com.docker.compose.project=$P"
       docker network ls -q --filter "label=com.docker.compose.project=$P"; } | wc -l)
if [ "$n" -eq 0 ]; then echo none; else echo present; fi
''')
        if (state == 'present') {
            // Compose needs values to parse the files; if the build failed before
            // the env file existed, use cleanup-only placeholders (not secrets).
            bashStep('''
if [ ! -f "$SMOKE_ENV_FILE" ]; then
  umask 077
  { echo "SECRET_KEY=cleanup-only"; echo "POSTGRES_PASSWORD=cleanup-only"; echo "CI_IMAGE=$CI_IMAGE"; } > "$SMOKE_ENV_FILE"
fi
''')
            smokeCompose('down --volumes --remove-orphans --timeout 20')
        } else {
            echo "Cleanup: no smoke-test resources for ${env.COMPOSE_PROJECT_NAME}"
        }
    } catch (err) {
        problems << "smoke stack: ${err}"
    }

    // 2. Test container: exact, guarded name only (R11d).
    try {
        bashStep('''
if docker container inspect "$TEST_CONTAINER" >/dev/null 2>&1; then
  echo "+ docker rm -f $TEST_CONTAINER"
  docker rm -f "$TEST_CONTAINER" >/dev/null
fi
''')
    } catch (err) {
        problems << "test container: ${err}"
    }

    // 3a. J7 local publish tags: exact, guarded names only, and only while
    //     they still point to THIS build's image (never -f, never by ID).
    //     Must run before step 3, or step 3 would only untag the image.
    def publishNamesOk = false
    try {
        assertPublishNames()
        publishNamesOk = true
    } catch (err) {
        echo "Cleanup: publish names unavailable (${err.message}); no publish tags were created"
    }
    if (publishNamesOk) {
        try {
            bashStep('''
for ref in "$PUBLISH_REPO:$PUBLISH_TAG" "$PUBLISH_REPO:$PUBLISH_LATEST_TAG"; do
  id=$(docker image inspect -f '{{.Id}}' "$ref" 2>/dev/null || true)
  [ -n "$id" ] || continue
  if [ -n "${CI_IMAGE_ID:-}" ] && [ "$id" = "$CI_IMAGE_ID" ]; then
    echo "+ docker image rm $ref"
    docker image rm "$ref" >/dev/null
  else
    echo "Cleanup: keeping $ref (not this build's image)"
  fi
done
''')
        } catch (err) {
            problems << "publish tags: ${err}"
        }
    }

    // 3. CI image: exact, guarded tag only; never -f, never by ID (R12a).
    try {
        bashStep('''
if docker image inspect "$CI_IMAGE" >/dev/null 2>&1; then
  echo "+ docker image rm $CI_IMAGE"
  docker image rm "$CI_IMAGE" >/dev/null
fi
''')
    } catch (err) {
        problems << "CI image: ${err}"
    }

    // 4. Temporary files: smoke env file and the J7 Docker config path (R4, R9).
    try {
        bashStep('''
case "$SMOKE_ENV_FILE" in */smoke-jenkins-*.env) rm -f "$SMOKE_ENV_FILE";; *) echo "Unexpected env file path"; exit 1;; esac
case "$DOCKER_CONFIG_TMP" in */docker-config-jenkins-*) rm -rf "$DOCKER_CONFIG_TMP";; *) echo "Unexpected DOCKER_CONFIG path"; exit 1;; esac
test ! -e "$SMOKE_ENV_FILE" && test ! -e "$DOCKER_CONFIG_TMP"
auth=$(find "$CI_TMP" -maxdepth 3 -name config.json 2>/dev/null || true)
if [ -n "$auth" ]; then echo "LEFTOVER Docker client config: $auth"; exit 1; fi
echo "Cleanup: temporary env file and DOCKER_CONFIG path are absent; no Docker config.json in $CI_TMP"
''')
    } catch (err) {
        problems << "temporary files: ${err}"
    }

    // 5. Verify: nothing left behind, protected resources untouched (R12b).
    try {
        bashStep('''
P="$COMPOSE_PROJECT_NAME"
fail=0
left=$( { docker ps -aq --filter "label=com.docker.compose.project=$P"
          docker ps -aq --filter "name=^${P}-"
          docker volume ls -q --filter "name=^${P}_"
          docker network ls -q --filter "name=^${P}_"; } )
if [ -n "$left" ]; then echo "LEFTOVER resources of $P: $(echo $left)"; fail=1; fi
if docker image inspect "$CI_IMAGE" >/dev/null 2>&1; then echo "LEFTOVER image $CI_IMAGE"; fail=1; fi
# J7: the build's image must be gone entirely (no publish tag kept it alive).
if [ -n "${CI_IMAGE_ID:-}" ] && docker image inspect "$CI_IMAGE_ID" >/dev/null 2>&1; then
  echo "LEFTOVER image $CI_IMAGE_ID still tagged: $(docker image inspect -f '{{join .RepoTags " "}}' "$CI_IMAGE_ID")"; fail=1
fi
if [ -f "$BASELINE_FILE" ]; then
  was=$(sed -n 's/^local_image=//p' "$BASELINE_FILE")
  now=$(docker image inspect -f '{{.Id}}' clientflow-crm:local 2>/dev/null || echo absent)
  if [ "$now" != "$was" ]; then echo "PROTECTED IMAGE CHANGED: clientflow-crm:local $was -> $now"; fail=1; fi
  for v in $(sed -n 's/^volume=//p' "$BASELINE_FILE"); do
    docker volume inspect "$v" >/dev/null 2>&1 || { echo "PROTECTED VOLUME MISSING: $v"; fail=1; }
  done
  # J7: every local tag of the Docker Hub repository that existed before
  # this build (e.g. :latest) still points to the same image.
  while read -r ref id; do
    [ -n "$ref" ] || continue
    now=$(docker image inspect -f '{{.Id}}' "$ref" 2>/dev/null || echo absent)
    if [ "$now" != "$id" ]; then echo "PROTECTED TAG CHANGED: $ref $id -> $now"; fail=1; fi
  done < <(sed -n 's/^repo_tag=//p' "$BASELINE_FILE")
  if [ "$fail" -eq 0 ]; then
    echo "Verified: no leftovers; clientflow-crm:local unchanged; all $(grep -c '^volume=' "$BASELINE_FILE" || true) pre-existing volume(s) present; $(grep -c '^repo_tag=' "$BASELINE_FILE" || true) pre-existing $PUBLISH_REPO tag(s) unchanged"
  fi
  rm -f "$BASELINE_FILE"
else
  echo "No baseline recorded (Preflight did not run); leftover check only"
  if [ "$fail" -eq 0 ]; then echo "Verified: no leftovers"; fi
fi
exit "$fail"
''')
    } catch (err) {
        problems << "verification: ${err}"
    }

    // 6. Workspace.
    try {
        cleanWs(deleteDirs: true, notFailBuild: true)
    } catch (err) {
        problems << "workspace: ${err}"
    }

    if (problems) {
        currentBuild.result = 'FAILURE'
        echo "CLEANUP PROBLEMS: ${problems.join('; ')}"
    }
}

// Runs INSIDE the mount-free test container as uid 1000 (R1).
def testScript() {
    return '''#!/bin/bash
set -euo pipefail
echo "== Isolation self-check (inside the test container)"
id
for p in /var/run/docker.sock /run/docker.sock /var/jenkins_home; do
  if [ -e "$p" ]; then echo "ISOLATION FAILURE: $p is visible"; exit 90; fi
done
if grep -qE ' (/var/jenkins_home|/var/run/docker.sock|/run/docker.sock) ' /proc/self/mountinfo; then
  echo "ISOLATION FAILURE: a Jenkins path is mounted"; exit 90
fi
echo "No Docker socket and no jenkins_home visible: OK"

# Writable copy of the read-only source (the app creates instance/ at start).
cp -r /tmp/src /tmp/work
cd /tmp/work
python --version
python -m venv /tmp/venv
. /tmp/venv/bin/activate
python -m pip install --progress-bar off -q -r requirements.txt
python -m pip check

mkdir -p /tmp/reports
set +e
python -m pytest -v -ra -p no:cacheprovider \
  --junitxml=/tmp/reports/junit.xml -o junit_family=xunit2 2>&1 | tee /tmp/reports/pytest-output.txt
rc=${PIPESTATUS[0]}
set -e
if [ "$rc" -ne 0 ]; then echo "pytest failed (exit $rc)"; exit "$rc"; fi

echo "== Migration check: flask db upgrade + flask db check (temporary SQLite)"
export FLASK_APP=wsgi
SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export SECRET_KEY
export DATABASE_URL="sqlite:////tmp/ci-migration-check.db"
flask db upgrade
flask db check
echo "TESTS AND MIGRATION CHECK PASSED"
'''
}

// Runs INSIDE the smoke-test web container (R6). Same checks as GitHub Actions.
def smokeChecksPy() {
    return '''import json, sys, urllib.error, urllib.request

BASE = "http://127.0.0.1:8000"


def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


failures = []
status, body = get("/health")
print("/health ->", status, body.strip()[:200])
try:
    healthy = status == 200 and json.loads(body).get("status") == "ok"
except ValueError:
    healthy = False
if not healthy:
    failures.append("/health")

status, body = get("/login")
print("/login ->", status)
if status != 200 or "<form" not in body.lower():
    failures.append("/login")

status, _ = get("/static/css/style.css")
print("/static/css/style.css ->", status)
if status != 200:
    failures.append("static CSS")

if failures:
    print("SMOKE CHECK FAILURES:", ", ".join(failures))
    sys.exit(1)
print("Smoke HTTP checks passed")
'''
}
