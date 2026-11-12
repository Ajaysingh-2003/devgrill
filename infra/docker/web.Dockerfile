# The web app as a production server (Next.js standalone output). Built from the repo root:
#   docker build -f infra/docker/web.Dockerfile -t devgrill/web:local .
#
# NEXT_PUBLIC_* values are compiled into the browser bundle, so they are build arguments.
# Behind a TLS-intercepting proxy, pass its root CA as a build secret (infra/docker/README.md):
#   --secret id=extra_ca,src=infra/docker/extra-ca.pem
# Without it the secret is simply absent (CI).

FROM node:24-slim AS build
ARG NEXT_PUBLIC_SITE_URL=https://devgrill.localhost
ARG NEXT_PUBLIC_GATEWAY_URL=wss://gateway.devgrill.localhost
ENV NEXT_TELEMETRY_DISABLED=1 TURBO_TELEMETRY_DISABLED=1 NEXT_OUTPUT=standalone \
    NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL NEXT_PUBLIC_GATEWAY_URL=$NEXT_PUBLIC_GATEWAY_URL
WORKDIR /repo
RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml turbo.json ./
COPY apps/web/package.json apps/web/
COPY packages/ui/package.json packages/ui/
COPY packages/tokens/package.json packages/tokens/
COPY packages/config/package.json packages/config/
COPY packages/api-client/package.json packages/api-client/
RUN --mount=type=secret,id=extra_ca,required=false \
    --mount=type=cache,target=/root/.local/share/pnpm/store \
    if [ -s /run/secrets/extra_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/extra_ca; fi; \
    corepack install && pnpm install --frozen-lockfile
COPY apps/web apps/web
COPY packages packages
COPY scripts scripts
RUN pnpm turbo run build --filter=@devgrill/web

# One-shot jobs that need the whole workspace (Better Auth's schema migration).
FROM build AS tools
WORKDIR /repo/apps/web

FROM node:24-slim AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
# The server is `node server.js`: the base image's npm and corepack aren't needed, and their
# bundled packages (undici, brace-expansion) are what the image scan flags otherwise.
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
    /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack
WORKDIR /app
COPY --from=build --chown=node:node /repo/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /repo/apps/web/.next/static apps/web/.next/static
# No public/ folder: the app's icons and images come from app/ (icon.svg, opengraph-image).
USER node
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
