# packages/maxitor/maxitor-web/Dockerfile — Maxitor built from this repository, client included.
#
# The client is built in its own stage from the sources here, and the runtime
# installs the uv workspace from the repository, AOA from the submodule
# ``external/aoa`` — no ``aoa-*`` package ever comes from PyPI.

FROM node:22-alpine AS client-build
WORKDIR /repo/packages/maxitor/maxitor-web/client
COPY packages/maxitor-tokens/ /repo/packages/maxitor-tokens/
COPY packages/gnomon-graph-viewer/ /repo/packages/gnomon-graph-viewer/
COPY packages/maxitor/maxitor-web/client/package.json packages/maxitor/maxitor-web/client/package-lock.json packages/maxitor/maxitor-web/client/renderer.lock.json ./
RUN node ../../../gnomon-graph-viewer/scripts/release.mjs --check renderer.lock.json && npm ci --ignore-scripts
COPY packages/maxitor/maxitor-web/client/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
# The map's layouts: ``sfdp`` runs on the server (spec 040).
RUN apt-get update && apt-get install -y --no-install-recommends graphviz && rm -rf /var/lib/apt/lists/*
WORKDIR /repo
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
COPY packages ./packages
COPY external/aoa/packages ./external/aoa/packages
RUN uv sync --frozen --no-dev --package maxitor --extra web
COPY --from=client-build /repo/packages/maxitor/maxitor-web/client/dist ./packages/maxitor/maxitor-web/maxitor/web/static
ENV MAXITOR_API_HOST=0.0.0.0
ENV MAXITOR_API_PORT=8101
ENV PATH="/repo/.venv/bin:$PATH"
EXPOSE 8101
CMD ["maxitor"]
