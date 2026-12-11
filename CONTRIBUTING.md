# Contributing to SWDIAS

## Local Setup

1. Install Node.js 20+, pnpm 9+, Python 3.12+, and Docker.
2. Install workspace JS dependencies and git hooks:
   ```bash
   pnpm install
   pre-commit install
   ```
3. Start the full stack:
   ```bash
   make up
   ```

## Code Standards

- **Python (`apps/api`)**: Strict type hints on all functions (no unjustified `Any`), formatted with `black`, linted with `ruff`, type-checked with `mypy --strict`. Use `core.logging.get_logger` instead of `print`.
- **TypeScript (`apps/web`, `packages/*`)**: Strict TypeScript (`tsc --noEmit`), ESLint (`next/core-web-vitals`), and Prettier.
- **UI & Design Tokens**: All colors, typography, radii, and spacing must come from `packages/design-tokens`.
- **Pre-commit**: Every commit must pass `.pre-commit-config.yaml` and `lint-staged` checks.
