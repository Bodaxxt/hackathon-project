# Smart Weather-Driven Irrigation Advisory System (SWDIAS)

SWDIAS is a zero-hardware irrigation advisory platform for smallholder farmers that ingests weather forecasts, computes FAO Penman-Monteith reference evapotranspiration ($\text{ET}_0$) alongside crop coefficients ($K_c$), and delivers daily irrigation recommendations across a Web Dashboard, Mobile App, SMS, and WhatsApp.

## Prerequisites

- **Node.js** 20+
- **pnpm** 9+
- **Python** 3.12+
- **Docker** & **Docker Compose** v2

## Quick Start

Copy `.env.example` to `.env` if you want to customize local credentials, then run:

```bash
make up
make logs
make down
```

- API health check: `http://localhost:8000/health` (or `http://localhost/api/health` via Nginx)
- Web dashboard: `http://localhost:3000` (or `http://localhost` via Nginx)
- MinIO console: `http://localhost:9001`

## Architecture

```text
+-------------------------------------------------------------------+
|                        Nginx Reverse Proxy                        |
|                    /api/* -> api:8000 | /* -> web:3000            |
+-------------------------------+-----------------------------------+
                                |
          +---------------------+---------------------+
          |                                           |
          v                                           v
+-------------------+                       +-------------------+
|   apps/web        |                       |   apps/api        |
|   Next.js 14      |                       |   FastAPI         |
|   App Router      |                       |   SQLAlchemy 2.0  |
+-------------------+                       +----+----+----+----+
                                                 |    |    |
                         +-----------------------+    |    +-----------------------+
                         v                            v                            v
               +-------------------+        +-------------------+        +-------------------+
               | PostgreSQL 16     |        | Redis 7           |        | MinIO             |
               | + PostGIS 3.4     |        | Cache / Queue     |        | S3 Storage        |
               +-------------------+        +-------------------+        +-------------------+
```

## Folder Map

| Path                     | Purpose                                                                                         |
| :----------------------- | :---------------------------------------------------------------------------------------------- |
| `apps/api`               | FastAPI backend, Alembic migrations, and pytest suite                                           |
| `apps/web`               | Next.js 14 App Router dashboard (Arabic RTL default)                                            |
| `apps/mobile`            | Flutter 3.24 mobile app scaffold (Sprint 1+)                                                    |
| `packages/design-tokens` | Shared color, typography, radius, and spacing tokens (`tokens.json`, `tokens.css`, `tokens.ts`) |
| `packages/shared-types`  | Placeholder for OpenAPI-generated TypeScript types                                              |
| `infra`                  | Docker Compose definitions, Nginx config, and operational scripts                               |
| `.github/workflows`      | GitHub Actions CI pipelines for API, Web, and security scanning                                 |

## Production Deployment

### Option A: Docker Compose (VPS / Cloud VM)

```bash
cp .env.example .env
# Set strong POSTGRES_PASSWORD, MINIO_ROOT_PASSWORD, JWT_SECRET_KEY, CORS_ORIGINS, NEXT_PUBLIC_API_URL
docker compose -f infra/docker-compose.prod.yml up -d --build
```

The `api` service automatically runs `alembic upgrade head` before starting Uvicorn, and Nginx serves `/` (Web) and `/api/*` (API) on port 80.

### Option B: Render Blueprint

Connect this repository to Render using [`render.yaml`](render.yaml) and provide a PostGIS-enabled PostgreSQL `DATABASE_URL` (e.g., Supabase or Neon with PostGIS).
