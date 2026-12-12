# Build Notes — Open LTV Analytics

## What Was Built

**Open LTV Analytics** (*Free LTV & Cohort Analytics*) is a self-hosted DTC e-commerce analytics application in `/workspace/standalone-repos-wave2/open-ltv-analytics`.

### Backend (`app/`, Python 3.13 + FastAPI + DuckDB + uv)
- `app/config.py` — `.env` reader/writer, secret masking (`shpat_••••••1234`), strict validation rejecting newline/control-character injection and invalid Shopify domains, `SHOP_DOMAIN` / `SHOPIFY_STORE_DOMAIN` support, integration status reporting.
- `app/db.py` — Thread-safe embedded DuckDB warehouse (`data/ltv.duckdb`) with vectorized `pandas.DataFrame` bulk inserts (`bulk_insert`) and CRUD for `orders`, `order_items`, `sku_costs`, `ad_spend`, `cost_settings`, and `app_meta`.
- `app/seed.py` — Deterministic 18-month synthetic DTC demo store (*Solstice Wellness*, seed `20261212`, `2025-06-01` through `2026-11-30`): 2,527 customers, 5,668 orders, 8 SKUs, 4 channels (`Meta Ads`, `Google Ads`, `TikTok Ads`, `Organic / Direct`), subscription vs. one-time cohorts, daily ad spend, discounts, and refunds.
- `app/analytics.py` — DuckDB SQL analytics engine computing:
  - Acquisition cohort LTV & retention heatmap at `0 / 30 / 60 / 90 / 180 / 365` days (`revenue_ltv`, `margin_ltv`, `retention_pct`) with maturity masking and channel/order-type filters.
  - CAC payback curves per channel or monthly cohort with interpolated breakeven day marker and LTV:CAC ratios.
  - Repurchase conversion rates (`1st→2nd`, `2nd→3rd`, `3rd→4th`) and time-between-orders distribution histograms (`1st→2nd`, `2nd→3rd`).
  - First-order to second-order product journeys (Sankey nodes/links + full sortable transition metrics).
  - Subscription vs. one-time cohort comparison (curves, summary KPIs, monthly breakdown).
  - Daily and monthly P&L (gross revenue, discounts, refunds, net revenue, SKU COGS, shipping, payment fees, handling, gross profit, ad spend, contribution margin, MER) dynamically reflecting edited SKU COGS and cost settings.
- `app/forecasting.py` — Pure NumPy/SciPy forecasting engine clearly marked as statistical estimates with intervals:
  - Damped Holt-Winters weekly-seasonal exponential smoothing for 90-day daily revenue forecast (80% & 95% confidence intervals).
  - BG/NBD + Gamma-Gamma MLE CLV model with bootstrap 80% intervals (P10–P90) by acquisition cohort, plus optional `pymc-marketing` detection.
- `app/ingestion.py` — Native multi-line Shopify Orders CSV parser (with downloadable template, `replace`/`append` modes, strict 400 validation) and live Shopify Admin API sync (validated domain/token; upstream auth/rate-limit/network errors return `401`/`403`/`429`/`502`, never `500`).
- `app/main.py` — FastAPI server with all `/api/*` endpoints, CSV exports on every table, and SPA static serving from `web/dist`.

### Frontend (`web/`, Vite + React 18 + TypeScript + Tailwind + Recharts)
- Obsidian dark-mode theme (`#09090b` canvas, `#111114` cards, subtle borders, `#10b981` accent) with persisted light-mode toggle (`localStorage` key `ltv_theme`) and anti-flash inline script in `web/index.html`.
- Responsive persistent desktop sidebar (`>= lg`) + mobile sticky header and slide-over drawer (`< lg`), `DEMO DATA` badge whenever no live API keys are configured, and footer CTA linking `https://ai-commerce-community.up.railway.app`.
- Pages: Overview (`/`), Cohort LTV & Heatmap (`/cohorts`), CAC Payback & Ad Spend CRUD (`/payback`), Repurchase & Subscriptions (`/retention`), Product Journeys Sankey + Sortable Table (`/journeys`), Daily/Monthly P&L + Cost Settings + SKU COGS CRUD (`/pnl`), 90-Day Revenue & CLV Forecast (`/forecast`), Data Sources (`/data`), and Settings (`/settings`).

### Operations & Packaging
- `start.sh` (executable, default `PORT=8111`, `.env` bootstrap from `.env.example`, port-in-use guard, `uv sync`, `web/dist` build if missing).
- `Dockerfile`, `docker-compose.yml`, `.env.example`, `.gitignore`, `.dockerignore`, `LICENSE` (MIT), `pyproject.toml`, `uv.lock`, `.python-version` (`3.13`), `README.md`.

---

## API Routes

| Method | Route | Description |
|---|---|---|
| `GET` | `/api/health` | Service status, active brand, `live_keys_configured`, `is_demo_data`, order/customer counts |
| `GET` | `/api/overview` | Executive KPIs, monthly P&L series, channel payback snapshot, subscription split |
| `GET` | `/api/cohorts` | Cohort LTV & retention heatmap (`metric`, `channel`, `order_type`, `format=json\|csv`) |
| `GET` | `/api/payback` | CAC payback curves & breakeven day (`group_by=channel\|cohort`, `format=json\|csv`) |
| `GET` | `/api/ad-spend` | List ad spend entries (`channel`, `start_date`, `end_date`, `limit`, `format=json\|csv`) |
| `POST` | `/api/ad-spend` | Create an ad spend entry |
| `PUT` | `/api/ad-spend/{spend_id}` | Update an ad spend entry |
| `DELETE` | `/api/ad-spend/{spend_id}` | Delete an ad spend entry |
| `GET` | `/api/repurchase` | Repeat rates & time-between-orders histogram (`format=json\|csv`) |
| `GET` | `/api/product-journey` | 1st→2nd product Sankey & transition table (`min_customers`, `format=json\|csv`) |
| `GET` | `/api/subscriptions` | Subscription vs. one-time cohorts comparison (`format=json\|csv`) |
| `GET` | `/api/pnl` | Daily/monthly P&L (`granularity=daily\|monthly`, `start_date`, `end_date`, `format=json\|csv`) |
| `GET` | `/api/sku-costs` | List SKU COGS & margins (`format=json\|csv`) |
| `POST` | `/api/sku-costs` | Create/upsert SKU COGS |
| `PUT` | `/api/sku-costs/{sku}` | Update SKU COGS |
| `DELETE` | `/api/sku-costs/{sku}` | Delete custom SKU COGS override |
| `GET` | `/api/cost-settings` | Read variable order cost settings |
| `PUT` | `/api/cost-settings` | Update variable order cost settings |
| `GET` | `/api/forecast` | 90-day Holt-Winters revenue + BG/NBD & Gamma-Gamma CLV (`horizon_days`, `table=revenue\|clv`, `format=json\|csv`) |
| `GET` | `/api/data/template` | Download Shopify-compatible Orders CSV template |
| `POST` | `/api/data/upload-csv` | Upload Shopify Orders CSV (`file`, `mode=replace\|append`) |
| `POST` | `/api/data/sync-shopify` | Sync live orders from Shopify Admin API (`mode`, `max_pages`, `created_at_min`) |
| `POST` | `/api/data/reset-demo` | Reset DuckDB warehouse to deterministic demo store |
| `GET` | `/api/settings` | Masked `.env` settings, integration statuses, cost settings |
| `POST` | `/api/settings` | Validate & persist `.env` settings (rejects injection; never echoes secrets) |

---

## Observed Verification Results

### 1. Automated Test Suite (`uv run pytest -q`)
- Result: **`12 passed, 1 warning in 4.86s`** (exit code `0`).
- Warning observed: `StarletteDeprecationWarning` from `fastapi/testclient.py` regarding `httpx` vs `httpx2`.
- Coverage: deterministic demo seeding, cohort monotonicity & maturity, CAC payback & breakeven interpolation, repurchase & product journeys, subscription vs. one-time comparison, Holt-Winters & BG/NBD + Gamma-Gamma intervals, all GET JSON + CSV export routes, Ad Spend CRUD, SKU COGS & Cost Settings CRUD, CSV upload + demo reset, `.env` secret masking & injection rejection, Shopify sync validation & upstream error mapping (`400`/`401`/`502`), and 4xx validation on malformed inputs.

### 2. Frontend Build & Typecheck (`cd web && npm install && npm run build && npx tsc --noEmit`)
- `npm install`: `up to date, audited 173 packages in 464ms`, `found 0 vulnerabilities` (exit code `0`).
- `npm run build` (`tsc --noEmit && vite build`): transformed `2009` modules, built in `2.40s` (exit code `0`):
  - `dist/index.html` — `1.06 kB` (`gzip: 0.55 kB`)
  - `dist/assets/index-C_w6Ao4-.css` — `19.70 kB` (`gzip: 4.46 kB`)
  - `dist/assets/index-BPAL2NqA.js` — `692.31 kB` (`gzip: 187.57 kB`)
- `npx tsc --noEmit`: exit code `0`, zero TypeScript errors.

### 3. Live Server Boot (`./start.sh`) & `curl` Smoke Test (Port 8111)
- Booted cleanly via `./start.sh` on `http://127.0.0.1:8111`.
- Port-in-use guard verified: invoking `./start.sh` while listening exited non-zero with `ERROR: Port 8111 is already in use.`
- Verified all 17 GET JSON routes (`200`), all 11 CSV export/template routes (`200`), Ad Spend POST/PUT/DELETE (`201`/`200`/`200`), SKU COGS POST/PUT/DELETE (`201`/`200`/`200`), Cost Settings PUT (`200`), CSV upload + demo reset (`200`), 9 bad-input checks returning `400`/`404`/`422` (zero `500` responses), and SPA routes `/`, `/cohorts`, `/forecast` (`200`).
- Observed live `/api/health`: `{"status":"ok","service":"open-ltv-analytics","version":"0.1.0","port":8111,"brand_name":"Solstice Wellness","live_keys_configured":false,"is_demo_data":true,"data_source":"demo","order_count":5668,"customer_count":2527,"min_date":"2025-06-01","max_date":"2026-11-30"}`.
- Server stopped after verification; socket bind confirmed port `8111` is free.
