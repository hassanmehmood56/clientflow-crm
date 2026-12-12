// ClientFlow CRM -- Jenkins pipeline (Phase J5: CI stages only, NO publish).
//
//   Checkout -> Preflight -> Test -> Build image -> Smoke test
//
// Design (JENKINS_IMPLEMENTATION_PLAN.md S8, JENKINS_J5_PLAN.md R1-R12):
// - Mirrors .github/workflows/ci-cd.yml (same requirements.txt, pytest,
//   flask db check, Dockerfile, compose.yaml and smoke checks); neither
//   system depends on the other.
// - NO credentials are used in J5: no Docker Hub login, no push. Publish
//   (main only) is added in J6.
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
//   local clientflow-crm:local image and every pre-existing volume are
//   verified untouched at the end of each build.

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
                    bashStep('''
test "$(git rev-parse HEAD)" = "$GIT_COMMIT"
echo "Branch: ${GIT_BRANCH:-unknown}"
git log -1 --format='Commit:  %H%nSubject: %s%nDate:    %cI'
''')
                }
            }
        }

        stage('Preflight') {
            steps {
                script {
                    assertCiNames()
                    ensureCiPaths()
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

# R12b: baseline of what must survive this build.
{
  echo "local_image=$(docker image inspect -f '{{.Id}}' clientflow-crm:local 2>/dev/null || echo absent)"
  docker volume ls -q | sort | sed 's/^/volume=/'
} > "$BASELINE_FILE"
echo "Baseline: clientflow-crm:local=$(sed -n 's/^local_image=//p' "$BASELINE_FILE" | cut -c1-19), $(grep -c '^volume=' "$BASELINE_FILE" || true) pre-existing volume(s)"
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
echo "+ docker build -t $CI_IMAGE ."
docker build --progress=plain \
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
                currentBuild.description = "${env.SHORT_SHA} | image ${imageId} | ${tests} tests passed | not published (J5)"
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
        // Reserved for the J6 publish stage (R9); never created in J5.
        env.DOCKER_CONFIG_TMP = "${t}/docker-config-${env.BUILD_TAG}".toString()
    }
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

    // 4. Temporary files: smoke env file and the (J6) Docker config path (R4, R9).
    try {
        bashStep('''
case "$SMOKE_ENV_FILE" in */smoke-jenkins-*.env) rm -f "$SMOKE_ENV_FILE";; *) echo "Unexpected env file path"; exit 1;; esac
case "$DOCKER_CONFIG_TMP" in */docker-config-jenkins-*) rm -rf "$DOCKER_CONFIG_TMP";; *) echo "Unexpected DOCKER_CONFIG path"; exit 1;; esac
test ! -e "$SMOKE_ENV_FILE" && test ! -e "$DOCKER_CONFIG_TMP"
echo "Cleanup: temporary env file and DOCKER_CONFIG path are absent"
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
if [ -f "$BASELINE_FILE" ]; then
  was=$(sed -n 's/^local_image=//p' "$BASELINE_FILE")
  now=$(docker image inspect -f '{{.Id}}' clientflow-crm:local 2>/dev/null || echo absent)
  if [ "$now" != "$was" ]; then echo "PROTECTED IMAGE CHANGED: clientflow-crm:local $was -> $now"; fail=1; fi
  for v in $(sed -n 's/^volume=//p' "$BASELINE_FILE"); do
    docker volume inspect "$v" >/dev/null 2>&1 || { echo "PROTECTED VOLUME MISSING: $v"; fail=1; }
  done
  if [ "$fail" -eq 0 ]; then
    echo "Verified: no leftovers; clientflow-crm:local unchanged; all $(grep -c '^volume=' "$BASELINE_FILE" || true) pre-existing volume(s) present"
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
