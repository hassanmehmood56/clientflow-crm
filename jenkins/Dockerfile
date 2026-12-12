# ClientFlow CRM -- custom Jenkins controller image.
#
# Official Jenkins LTS (JDK 21) + Docker CLI, Compose plugin and Buildx
# plugin + the minimum plugin set from jenkins/plugins.txt.
#
# Build (context is this jenkins/ folder only -- nothing from the CRM
# application is sent to the Docker daemon). Pass the project revision the
# files were built from (see VCS_REF below), e.g. in Git Bash:
#   ref=$(git rev-parse HEAD); \
#   [ -n "$(git status --porcelain -- jenkins/)" ] && ref="$ref-dirty"; \
#   docker build --build-arg VCS_REF="$ref" \
#     -t clientflow-jenkins:2.580.3-2 -f jenkins/Dockerfile jenkins
#
# Security notes:
# - No credentials, tokens or passwords are baked in. Jenkins credentials
#   are created later in the Jenkins UI and stored in the jenkins_home
#   volume, never in this image.
# - The Docker CLI is installed, but the image does NOT contain or grant
#   Docker access by itself. Access only exists if /var/run/docker.sock is
#   mounted at runtime (Phase J2, see JENKINS_IMPLEMENTATION_PLAN.md S4).
# - root is used only for the apt step; the image ends as the unprivileged
#   `jenkins` user (uid 1000) from the official image.

# Official Jenkins LTS 2.580.3 on Debian 13 (trixie), Eclipse Temurin JDK 21.
FROM jenkins/jenkins:2.580.3-jdk21

# Pinned Docker client packages from Docker's official Debian repository
# (versions available for trixie/amd64 on 2026-12-12). Pinning keeps
# rebuilds reproducible; bump them deliberately.
ARG DOCKER_CLI_VERSION=5:29.10.2-1~debian.13~trixie
ARG DOCKER_COMPOSE_VERSION=5.8.1-1~debian.13~trixie
ARG DOCKER_BUILDX_VERSION=0.39.1-1~debian.13~trixie

USER root

# Docker's apt repository (signed; apt verifies every package against the
# downloaded key) and ONLY the client-side packages: no Docker Engine
# (dockerd), no containerd -- Jenkins talks to Docker Desktop's engine.
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl; \
    install -m 0755 -d /etc/apt/keyrings; \
    curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc; \
    chmod a+r /etc/apt/keyrings/docker.asc; \
    . /etc/os-release; \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian ${VERSION_CODENAME} stable" \
        > /etc/apt/sources.list.d/docker.list; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        "docker-ce-cli=${DOCKER_CLI_VERSION}" \
        "docker-compose-plugin=${DOCKER_COMPOSE_VERSION}" \
        "docker-buildx-plugin=${DOCKER_BUILDX_VERSION}"; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*

# Back to the official unprivileged user for everything else (and at runtime).
USER jenkins

# Plugins: installed into the reference directory, which the official
# entrypoint copies into $JENKINS_HOME on first start.
COPY --chown=jenkins:jenkins plugins.txt /usr/share/jenkins/ref/plugins.txt
# The cleanup runs in the SAME layer, so the plugin manager's download cache
# (public update-center metadata, ~27 MB) never reaches the image -- and so
# is never copied into the jenkins_home volume on first start. Only cache and
# temporary paths are removed: the installed plugins live in
# /usr/share/jenkins/ref/plugins and are untouched. /var/jenkins_home itself
# stays as created by the official image (owner jenkins).
RUN set -eux; \
    jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt; \
    jenkins-plugin-cli --list; \
    rm -rf /var/jenkins_home/.cache/jenkins-plugin-management-cli \
           /tmp/plugin-installation-manager-downloads* \
           /tmp/hsperfdata_jenkins; \
    rmdir --ignore-fail-on-non-empty /var/jenkins_home/.cache

# Build-time self-test (runs as `jenkins`, writes no files): fail the build
# unless the image contains the expected tools, is non-root, and carries no
# plugin-manager cache.
RUN set -eux; \
    test "$(id -u)" != "0"; \
    test "$(id -un)" = "jenkins"; \
    java -version 2>&1 | grep -q 'version "21'; \
    test "$(java -jar /usr/share/jenkins/jenkins.war --version)" = "${JENKINS_VERSION}"; \
    docker --version; \
    docker compose version; \
    docker buildx version; \
    test ! -e /var/jenkins_home/.cache/jenkins-plugin-management-cli; \
    test -z "$(ls -A /var/jenkins_home)"; \
    test "$(stat -c %U /var/jenkins_home)" = "jenkins"; \
    rm -rf /tmp/hsperfdata_jenkins

# Project revision the jenkins/ files were built from. Never invented:
# pass `git rev-parse HEAD` at build time, suffixed "-dirty" when jenkins/
# has uncommitted changes (git-describe convention). Default: "unknown".
ARG VCS_REF=unknown

# OCI labels. Every label inherited from the official base image is
# overridden so none of them describes the wrong project:
# - source / url / vendor: this project (the base image is recorded in
#   base.name + base.digest instead).
# - revision: VCS_REF above, not the jenkinsci/docker commit.
# - licenses: the ClientFlow CRM repository declares no license, so
#   "NOASSERTION" (SPDX) rather than the base image's "MIT". Jenkins itself
#   remains MIT-licensed, as recorded by the base image.
LABEL org.opencontainers.image.title="clientflow-jenkins" \
      org.opencontainers.image.description="ClientFlow CRM Jenkins controller: Jenkins LTS 2.580.3 (JDK 21) with Docker CLI, Compose and Buildx" \
      org.opencontainers.image.version="2.580.3-2" \
      org.opencontainers.image.source="https://github.com/hassanmehmood56/clientflow-crm" \
      org.opencontainers.image.url="https://github.com/hassanmehmood56/clientflow-crm" \
      org.opencontainers.image.revision="${VCS_REF}" \
      org.opencontainers.image.vendor="Hassan Mehmood (hassanmehmood56)" \
      org.opencontainers.image.licenses="NOASSERTION" \
      org.opencontainers.image.base.name="docker.io/jenkins/jenkins:2.580.3-jdk21" \
      org.opencontainers.image.base.digest="sha256:161ec15b027ea80911256552191034bf2aaede1aa39dd06ca1fef60d9b585be5"
