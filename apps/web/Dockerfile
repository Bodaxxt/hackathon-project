FROM node:20-alpine AS base

RUN corepack enable && corepack prepare pnpm@9.15.0 --activate

WORKDIR /app

COPY package.json pnpm-workspace.yaml ./
COPY packages/design-tokens/package.json ./packages/design-tokens/package.json
COPY packages/shared-types/package.json ./packages/shared-types/package.json
COPY apps/web/package.json ./apps/web/package.json

RUN pnpm install --filter @swdias/web... --no-frozen-lockfile

COPY packages ./packages
COPY apps/web ./apps/web

RUN pnpm --filter @swdias/web build

EXPOSE 3000

CMD ["pnpm", "--filter", "@swdias/web", "start"]
