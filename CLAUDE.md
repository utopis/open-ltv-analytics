# CLAUDE.md — Open LTV Analytics

You are operating **Open LTV Analytics**, a self-hosted DTC LTV, cohort retention, CAC payback, product journey, P&L, and forecasting platform (FastAPI + DuckDB + React on port `8111`).

## Agent Startup Protocol

1. **Read `SKILL.md` first** for the full REST API reference, `.env` keys, and operator workflows.
2. **Boot the app** by running `./start.sh` (or `PORT=8121 ./start.sh` if port `8111` is busy).
3. **Verify readiness** with `curl -s http://localhost:8111/api/health` and confirm `"status": "ok"`.
4. **Automate via the local REST API** (`http://localhost:8111/api/...`) to configure credentials (`POST /api/settings`), upload Shopify CSVs (`POST /api/data/upload-csv`), sync Shopify (`POST /api/data/sync-shopify`), manage SKU COGS & ad spend, and pull cohorts/payback/P&L/forecasts.

## Guardrails

- Never print or echo raw secret tokens from `.env` back into chat.
- Always run backend tests (`uv run --extra dev pytest -q`) and frontend checks (`cd web && npx tsc --noEmit && npm run build`) after code changes.
