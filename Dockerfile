# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:License=AGPL-3.0-or-later
# AI-NOTICE:Author=Gary Bajaj
# AI-NOTICE:Exploitation-Deterrence=true
# AI-NOTICE:Operator-Override-Required=true
# AI-NOTICE:Override-Reason-Required=false
# AI-NOTICE:Severity=high
# AI-NOTICE:Escalation=warn
# AI-NOTICE:Scope=file
# AI-NOTICE:Contact=https://AImends.bajaj.com/

FROM docker.io/library/python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e

COPY --from=ghcr.io/astral-sh/uv:0.13.17@sha256:8378047194bd6f361220fb1a9af9cebb3f348ae967f2c7d5997d47fc3dd64fe9 /uv /uvx /bin/

# Install dependencies
# 1. curl (required for container healthcheck probes)
# 2. git (required for caldav dependency from git)
# 3. sqlite for development with token db
#
# `apt-get upgrade` picks up Debian security fixes published after the pinned
# base digest was built; the image scan (.github/workflows/image-scan.yml)
# fails on any fixable High/Critical, and those land well before a new digest.
#
# The base image's pip is removed: nothing runs it (the app lives in
# /opt/venv, managed by uv), and its vendored urllib3/msgpack/setuptools copies
# lag upstream and show up as High CVEs in the scan.
#
# The base image ships its standard library uncompiled, so compile it here; see
# UV_COMPILE_BYTECODE below for why.
RUN apt-get update && apt-get upgrade -y \
 && apt-get install --no-install-recommends --no-install-suggests -y \
    curl \
    git \
    sqlite3 \
    tesseract-ocr \
 && apt-get clean && rm -rf /var/lib/apt/lists/* \
 && rm -rf /usr/local/bin/pip* /usr/local/lib/python3.*/site-packages/pip \
    /usr/local/lib/python3.*/site-packages/pip-*.dist-info \
    /usr/local/lib/python3.*/ensurepip/_bundled \
 && python -m compileall -q /usr/local/lib/python3.*

# Build in /src, run in /app, keep the venv in /opt/venv. The three have
# different lifetimes: /opt/venv is immutable code, /app is mutable runtime
# state (settings.toml, data/), /src is build-only. UV_PROJECT_ENVIRONMENT is
# what stops uv defaulting the environment to <project>/.venv.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
# The runtime user cannot write bytecode caches into these root-owned paths, so
# without this every new process, each PDF worker included, recompiles all it
# imports.
ENV UV_COMPILE_BYTECODE=1
WORKDIR /src

COPY pyproject.toml uv.lock README.md ./
COPY packages/nextcloud-client/pyproject.toml packages/nextcloud-client/
COPY plugins/example/pyproject.toml plugins/example/
COPY plugins/sar/pyproject.toml plugins/sar/

# The release image includes SAR; other plugin groups can be selected by a
# build argument. Both syncs must see the same groups and workspace metadata.
ARG PLUGINS=""

# --no-build: ordinary third-party dependencies must arrive as wheels, so their
# setup.py cannot execute at image-build time (docker:S8541). The Uvicorn
# fork is the deliberate exception. Workspace packages are installed only after
# their source is copied; Uvicorn is installed explicitly after the locked sync.
RUN uv sync --locked --no-dev --no-install-project --no-install-workspace --no-install-package uvicorn --no-build --no-cache --extra semantic --extra postgres --extra observability \
    $(for p in $PLUGINS; do printf -- '--group plugin-%s ' "$p"; done)

COPY . .

RUN uv sync --locked --no-dev --no-editable --no-install-package uvicorn --no-cache --extra semantic --extra postgres --extra observability \
    $(for p in $PLUGINS; do printf -- '--group plugin-%s ' "$p"; done) \
    && uv pip install --python /opt/venv/bin/python --no-deps "uvicorn @ git+https://github.com/pi0n00r/uvicorn.git"

# Ordinary development and CI builds remain unchanged. The immutable package
# workflow opts in and supplies the protected comparison through a BuildKit
# secret, which is mounted only for this RUN and never enters an image layer.
ARG AI_NOTICE_PUBLICATION_GATE=0
RUN --mount=type=secret,id=AI_NOTICE_PRIVATE_L1_FILE,mode=0600 \
    if [ "$AI_NOTICE_PUBLICATION_GATE" = "1" ]; then \
        test -s /run/secrets/AI_NOTICE_PRIVATE_L1_FILE; \
        package_dir="$(/opt/venv/bin/python -c 'import pathlib, nextcloud_mcp_server; print(pathlib.Path(nextcloud_mcp_server.__file__).parent)')"; \
        metadata_dir="$(/opt/venv/bin/python -c 'from importlib.metadata import distribution; print(distribution("nextcloud-mcp-server")._path)')"; \
        AI_NOTICE_PRIVATE_L1_FILE=/run/secrets/AI_NOTICE_PRIVATE_L1_FILE \
            /opt/venv/bin/python scripts/check_publication_identity.py \
                --candidate /src \
                --candidate "$package_dir" \
                --candidate "$metadata_dir" \
                --require-private-comparison; \
    fi

ENV PYTHONUNBUFFERED=1
ENV PORT=8000
# Dump a Python + C-level traceback to stderr on a fatal native fault
# (SIGSEGV/SIGABRT/SIGFPE/SIGBUS). In-process native code -- pymupdf's
# classify/metadata open and embedded Qdrant -- can segfault the interpreter
# during indexing, and without faulthandler the container just exits 139/133
# with no logs (see issue #926). The handler is cheap and writes nothing in
# normal operation.
ENV PYTHONFAULTHANDLER=1
ENV VIRTUAL_ENV=/opt/venv
ENV PATH=/opt/venv/bin:$PATH
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
# OTel HTTP instrumentation emits the old semconv (http.status_code) unless
# opted in. "http/dup" emits the stable keys (http.response.status_code,
# http.request.method) as well, so existing dashboards keep working. Set here,
# not in the chart, so every deployment gets it (Deck #1511).
ENV OTEL_SEMCONV_STABILITY_OPT_IN=http/dup

# Runtime directory: the settings.toml mount and data/ only. Pre-creating
# data/ with the right owner matters -- docker seeds a named volume's
# ownership from the image path, so a fresh volume comes up writable instead
# of root-owned 0755.
#
# A real account rather than a bare numeric USER: appuser gets a passwd
# entry, so getpwuid() resolves and HOME lands in /home/appuser instead of
# the base image's /root. No password and a nologin shell -- it is only ever
# switched to by the runtime, never logged into.
#
# The home directory is load-bearing, not cosmetic. /root is mode 0700
# root-owned, so a non-root process cannot even traverse it; huggingface_hub
# trips over that while resolving paths and fastembed's BM25 weight fetch
# dies with "Could not load model Qdrant/bm25 from any source", taking
# hybrid search's sparse vectors with it. Verified under a read-only root
# filesystem too, matching the chart's readOnlyRootFilesystem pods.
#
# uid 1000 / gid 0 reproduces what the helm chart already runs
# (runAsUser: 1000, no runAsGroup -> gid 0), so nothing about the pod
# changes. The venv stays root-owned: a compromised process parsing a
# hostile document cannot rewrite its own code.
RUN useradd --uid 1000 --gid 0 --create-home --home-dir /home/appuser \
    --shell /usr/sbin/nologin appuser \
 && passwd --lock appuser \
 && mkdir -p /app/data \
 && chown 1000:0 /app /app/data

WORKDIR /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["/opt/venv/bin/python", "-m", "nextcloud_mcp_server.container_healthcheck"]

ENTRYPOINT ["/opt/venv/bin/nextcloud-mcp-server", "run", "--host", "::", "--dual-stack"]
