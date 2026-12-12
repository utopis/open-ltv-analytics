---
name: open-ltv-analytics
description: Operate, configure, and query Open LTV Analytics (self-hosted FastAPI + DuckDB LTV, cohort retention, CAC payback, product journey, P&L, and BG/NBD + Gamma-Gamma CLV forecasting dashboard on port 8111).
---

# Open LTV Analytics — Agent Skill

Use this skill to boot, configure, ingest store data into, and run analytics workflows against **Open LTV Analytics** locally on `http://localhost:8111`.

---

## 1. Boot & Health Check

Start the server with one command (creates `.env` from `.env.example`, checks port `8111`, syncs `uv`, builds `web/dist` if missing, seeds demo store on first run):

```bash
./start.sh
```

Override the port if `8111` is busy:

```bash
PORT=8121 ./start.sh
```

Verify the server is healthy:

```bash
curl -s http://localhost:8111/api/health
```

Expected response includes `"status": "ok"`, `"service": "open-ltv-analytics"`, `"live_keys_configured"`, `"is_demo_data"`, `"order_count"`, and `"customer_count"`.

---

## 2. Live REST API Reference

Base URL: `http://localhost:8111`

### Health & Overview
- `GET /api/health` — Service status, active brand, demo/live flag, order & customer counts, date bounds.
- `GET /api/overview` — Executive KPIs (revenue, repeat rate, 90d LTV, MER, contribution margin) and trend series.

### Cohorts, Payback & Retention
- `GET /api/cohorts?metric=revenue_ltv&channel=Meta+Ads&order_type=all&format=json`
  - `metric`: `revenue_ltv` | `margin_ltv` | `retention_pct`
  - `order_type`: `all` | `subscription` | `one_time`
  - `format`: `json` | `csv`
- `GET /api/payback?group_by=channel&format=json` (`group_by`: `channel` | `cohort`)
- `GET /api/repurchase?format=json` — 1st→2nd, 2nd→3rd, 3rd→4th repeat rates and time-between-orders histogram.
- `GET /api/product-journey?min_customers=1&format=json` — 1st-order SKU → 2nd-order SKU transitions & Sankey nodes/links.
- `GET /api/subscriptions?format=json` — Subscription vs. one-time cohort comparison.

### Ad Spend CRUD
- `GET /api/ad-spend?channel=Meta+Ads&start_date=2025-01-01&end_date=2025-12-31&limit=250&format=json`
- `POST /api/ad-spend` — Create ad spend record:
  ```bash
  curl -s -X POST http://localhost:8111/api/ad-spend \
    -H "Content-Type: application/json" \
    -d '{"spend_date":"2026-01-15","channel":"Meta Ads","spend":4200.0,"notes":"Q1 prospecting"}'
  ```
- `PUT /api/ad-spend/{spend_id}` — Update an ad spend record (`spend_date`, `channel`, `spend`, `notes`).
- `DELETE /api/ad-spend/{spend_id}` — Delete an ad spend record.

### P&L, SKU COGS & Variable Cost Settings
- `GET /api/pnl?granularity=monthly&start_date=2025-01-01&end_date=2025-12-31&format=json` (`granularity`: `daily` | `monthly`)
- `GET /api/sku-costs?format=json` — List all SKUs with unit price, landed COGS, gross margin %, and units sold.
- `POST /api/sku-costs` — Upsert a SKU's COGS:
  ```bash
  curl -s -X POST http://localhost:8111/api/sku-costs \
    -H "Content-Type: application/json" \
    -d '{"sku":"SOL-SERUM-30","product_name":"Radiance Serum 30ml","category":"Core","unit_price":68.0,"cogs":14.50}'
  ```
- `PUT /api/sku-costs/{sku}` — Update COGS for an existing SKU (`product_name`, `category`, `unit_price`, `cogs`).
- `DELETE /api/sku-costs/{sku}` — Delete a custom SKU COGS override.
- `GET /api/cost-settings` — Read global shipping, payment fee, handling, and fallback COGS %.
- `PUT /api/cost-settings` — Update global variable cost settings:
  ```bash
  curl -s -X PUT http://localhost:8111/api/cost-settings \
    -H "Content-Type: application/json" \
    -d '{"shipping_cost_per_order":7.25,"payment_fee_pct":0.029,"payment_fee_fixed":0.30,"handling_cost_per_order":2.50,"default_cogs_pct":0.25}'
  ```

### Forecasting
- `GET /api/forecast?horizon_days=90&table=clv&format=json`
  - `horizon_days`: `14`–`180`
  - `table`: `clv` | `revenue` (applies when `format=csv`)

### Data Sources & Ingestion
- `GET /api/data/template` — Download sample Shopify Orders CSV template.
- `POST /api/data/upload-csv` — Upload Shopify Orders CSV (`multipart/form-data`, `file` + `mode=replace|append`):
  ```bash
  curl -s -X POST http://localhost:8111/api/data/upload-csv \
    -F "file=@orders_export.csv" \
    -F "mode=replace"
  ```
- `POST /api/data/sync-shopify` — Pull live orders from Shopify Admin API:
  ```bash
  curl -s -X POST http://localhost:8111/api/data/sync-shopify \
    -H "Content-Type: application/json" \
    -d '{"mode":"replace","max_pages":10,"created_at_min":"2025-01-01"}'
  ```
- `POST /api/data/reset-demo` — Reset DuckDB to the deterministic Solstice Wellness demo store.

### Settings
- `GET /api/settings` — Masked `.env` settings, integration statuses, and cost settings.
- `POST /api/settings` — Persist managed `.env` keys (validated, masked on read):
  ```bash
  curl -s -X POST http://localhost:8111/api/settings \
    -H "Content-Type: application/json" \
    -d '{"values":{"BRAND_NAME":"Acme Goods","SHOPIFY_STORE_DOMAIN":"acme-goods.myshopify.com","SHOPIFY_ACCESS_TOKEN":"shpat_..."}}'
  ```

---

## 3. Environment Variables (`.env`)

| Key | Default | Unlocks / Purpose | How to Obtain |
|---|---|---|---|
| `PORT` | `8111` | Local HTTP port | Any free local port. |
| `HOST` | `0.0.0.0` | Server bind interface | Leave as `0.0.0.0` or `127.0.0.1`. |
| `DUCKDB_PATH` | `./data/ltv.duckdb` | Local DuckDB warehouse path | Created automatically under `data/`. |
| `BRAND_NAME` | `Solstice Wellness` | Brand title in UI & exports | Your store name. |
| `DEFAULT_SHIPPING_COST` | `6.50` | P&L & margin LTV shipping cost ($) | From 3PL / shipping invoices. |
| `DEFAULT_PAYMENT_FEE_PCT` | `0.029` | Payment gateway % fee | Shopify Payments / Stripe rate. |
| `DEFAULT_PAYMENT_FEE_FIXED` | `0.30` | Payment gateway fixed fee ($) | Per-transaction fixed fee. |
| `DEFAULT_HANDLING_COST` | `2.25` | 3PL pick/pack fee per order ($) | From fulfillment contract. |
| `DEFAULT_COGS_PCT` | `0.28` | Fallback COGS % when SKU has no override | Average landed COGS ratio. |
| `SHOPIFY_STORE_DOMAIN` | *(blank)* | Live Shopify Admin API sync | Hostname only: `your-store.myshopify.com` (no `https://`). |
| `SHOPIFY_ACCESS_TOKEN` | *(blank)* | Live Shopify Admin API sync | Shopify Admin → Settings → Apps → Develop apps → Admin API (`read_orders`, `read_products`, `read_customers`). |
| `SHOPIFY_API_VERSION` | `2025-01` | Shopify REST API version | `YYYY-MM` format. |
| `META_AD_ACCOUNT_ID`, `META_ACCESS_TOKEN` | *(blank)* | Stored Meta Ads credentials | Meta Business Manager → System User token (`ads_read`). |
| `GOOGLE_ADS_CUSTOMER_ID`, `GOOGLE_ADS_DEVELOPER_TOKEN` | *(blank)* | Stored Google Ads credentials | Google Ads API Center. |
| `TIKTOK_ADVERTISER_ID`, `TIKTOK_ACCESS_TOKEN` | *(blank)* | Stored TikTok Ads credentials | TikTok Marketing API portal. |

---

## 4. Operator Workflows

1. **Connect Live Shopify Store & Pull Orders**
   - Call `POST /api/settings` with `BRAND_NAME`, `SHOPIFY_STORE_DOMAIN`, and `SHOPIFY_ACCESS_TOKEN`.
   - Trigger `POST /api/data/sync-shopify` with `{"mode": "replace", "max_pages": 10}`.
   - Verify `GET /api/health` shows `live_keys_configured: true` and updated `order_count`.

2. **Ingest a Shopify Orders CSV Export & Audit Unit Economics**
   - Upload the user's CSV via `POST /api/data/upload-csv` (`mode=replace`).
   - Update global shipping/fee assumptions via `PUT /api/cost-settings` and per-SKU COGS via `POST /api/sku-costs`.
   - Pull `GET /api/pnl?granularity=monthly` and summarize contribution margin %, MER, and top profit drivers.

3. **Channel CAC Payback & Breakeven Audit**
   - Log recent channel spend via `POST /api/ad-spend` (e.g., Meta Ads, Google Ads, TikTok Ads).
   - Query `GET /api/payback?group_by=channel` and report each channel's CAC, breakeven day, and 90d/180d/365d margin LTV:CAC ratios.

4. **Replenishment Flow Timing & Cross-Sell Strategy**
   - Query `GET /api/repurchase` for median & P75 days between 1st→2nd order.
   - Query `GET /api/product-journey?min_customers=5` to identify the highest-converting 1st-SKU → 2nd-SKU paths for post-purchase email/SMS flows.

5. **90-Day Cash Flow & Cohort CLV Forecast**
   - Call `GET /api/forecast?horizon_days=90` and export `format=csv&table=revenue` or `table=clv` for board decks or inventory planning.

---

## 5. Troubleshooting

- **Port 8111 already in use:** Run `PORT=8121 ./start.sh` or stop the conflicting process (`lsof -iTCP:8111 -sTCP:LISTEN`).
- **Missing `uv` or Node.js:** Install `uv` with `curl -LsSf https://astral.sh/uv/install.sh | sh` and Node.js 20+ via `nvm` or Homebrew.
- **Resetting the database:** Call `POST /api/data/reset-demo` or run `uv run python -m app.seed`, or delete `data/ltv.duckdb*` and restart `./start.sh`.
- **Frontend returns 503:** Build the SPA bundle with `cd web && npm install && npm run build`.
