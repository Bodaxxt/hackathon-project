/**
 * Placeholder for OpenAPI-generated TypeScript types from the FastAPI schema.
 * Will be populated in Sprint 1 once domain endpoints are defined.
 */

export interface HealthResponse {
  status: "ok" | "degraded";
  version: string;
  db: "ok" | "error";
  redis: "ok" | "error";
}
