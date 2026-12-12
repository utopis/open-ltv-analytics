# Open LTV Analytics — Free Self-Hosted LTV & Cohort Analytics

Stop paying hundreds of dollars a month to paid SaaS analytics tools just to inspect customer lifetime value, cohort retention, CAC payback, and daily P&L.

**Open LTV Analytics** is a free, open-source, obsidian dark-mode (with light-mode toggle) LTV, cohort retention, CAC payback, product journey, and P&L dashboard built for the **[AI Commerce Community](https://ai-commerce-community.up.railway.app)**. Powered locally by **FastAPI + DuckDB** and **React + Tailwind + Recharts**, it runs on your own machine for **$0/mo** — no per-order pricing tiers, no data lock-in, and your customer orders never leave your infrastructure.

---

## What It Does

- **Cohort LTV & Retention Heatmap (30 / 60 / 90 / 180 / 365 Days):** Track acquisition cohorts across **Revenue LTV**, **Gross-Margin LTV**, and **% Customers Retained**, filterable by acquisition channel and first-order type (subscription vs. one-time), with automatic maturity masking.
- **CAC Payback Curves & Breakeven Day Marker:** Compare cumulative gross-margin LTV against CAC per channel or monthly cohort, with interpolated breakeven day markers and a built-in Ad Spend editor (create, edit, delete, CSV export).
- **Repurchase Rate & Time-Between-Orders Histogram:** Measure 1st→2nd, 2nd→3rd, and 3rd→4th repeat conversion rates plus median/mean/P75 reorder cadence histograms so you can time replenishment flows accurately.
- **Product Journey Sankey + Sortable Table:** Visualize first-order product → second-order product transitions as an interactive Sankey diagram paired with a searchable, sortable transition table.
- **Subscription vs. One-Time Cohort Comparison:** Compare subscriber vs. one-time cohorts side-by-side on AOV, repeat rate, retention, and 30–365d Revenue & Gross-Margin LTV.
- **Daily / Monthly P&L & Editable SKU COGS:** Full unit-economics P&L (gross revenue, discounts, refunds, net revenue, SKU COGS, shipping, payment fees, handling, ad spend, contribution margin, and MER) with live editable COGS per SKU and variable cost settings.
- **90-Day Revenue & Predictive LTV Forecast (Estimates with Intervals):** Damped Holt-Winters weekly-seasonal revenue forecast with 80% & 95% confidence bands, plus a built-in **BG/NBD + Gamma-Gamma** CLV model with bootstrap 80% intervals (and optional `pymc-marketing` extra detection).
- **Flexible Data Sources & CSV Exports Everywhere:** Boots instantly on a clearly-labeled deterministic demo store (**DEMO DATA** badge), supports native **Shopify Orders CSV** uploads (with downloadable template), and syncs live via the **Shopify Admin API**. Every table exports cleanly to CSV.

---

## Option 1 · 1-Prompt Setup (Claude Code / Antigravity / Cursor) — Fastest

> **Built-in AI Agent Support:** This repo ships with [`SKILL.md`](SKILL.md) and [`CLAUDE.md`](CLAUDE.md) so Claude Code, Antigravity, and Cursor automatically know how to boot the server, connect your Shopify/ad keys, ingest CSVs, and run cohort/payback/P&L workflows via the local REST API.

Paste this single sentence into Claude Code, Antigravity, or Cursor:

> *"Clone `https://github.com/utopis/open-ltv-analytics`, run `./start.sh`, and give me the local URL so I can open Open LTV Analytics and inspect the cohort heatmap, CAC payback curves, and P&L."*

---

## Option 2 · 1-Command Terminal Setup (Mac / Linux)

Requires Python 3.13+, [`uv`](https://docs.astral.sh/uv/), and Node.js 20+:

```bash
git clone https://github.com/utopis/open-ltv-analytics.git && cd open-ltv-analytics && ./start.sh
```

Then open **`http://localhost:8111`** in your browser.

`./start.sh` automatically copies `.env.example` to `.env` on first run, checks that port `8111` is available, syncs Python dependencies with `uv`, builds `web/dist` if missing, and boots the server. You can override the port anytime with `PORT=8112 ./start.sh`.

Reset the deterministic demo store at any time:

```bash
uv run python -m app.seed
```

---

## Option 3 · Docker

Prefer running inside a container?

```bash
git clone https://github.com/utopis/open-ltv-analytics.git
cd open-ltv-analytics
docker compose up
```

Then open **`http://localhost:8111`**. Your local DuckDB warehouse persists in `./data`.

*(You can also run `USE_DOCKER=1 ./start.sh` to verify port availability and launch Docker Compose in detached mode.)*

---

## Configuration Reference (`.env`)

Out of the box, Open LTV Analytics runs in **DEMO DATA** mode with zero external API keys. Configure keys via the in-app **Settings** page (`/settings`) or directly in `.env`. Secret tokens are validated, stored locally in `.env`, and always masked on read.

| Env Variable | Default | Required For | Notes |
|---|---|---|---|
| `PORT` | `8111` | HTTP server port | Override via `PORT=... ./start.sh` or `.env`. |
| `HOST` | `0.0.0.0` | Server bind address | Local network bind host. |
| `DUCKDB_PATH` | `./data/ltv.duckdb` | Local DuckDB warehouse | Stores orders, items, SKU COGS, ad spend, and cost settings. |
| `BRAND_NAME` | `Solstice Wellness` | Store label in UI | Demo placeholder brand; change to your store name. |
| `DEFAULT_SHIPPING_COST` | `6.50` | P&L & gross-margin LTV | Default fulfillment shipping cost per order ($). |
| `DEFAULT_PAYMENT_FEE_PCT` | `0.029` | P&L & gross-margin LTV | Payment gateway percentage fee (e.g. `0.029` = 2.9%). |
| `DEFAULT_PAYMENT_FEE_FIXED` | `0.30` | P&L & gross-margin LTV | Fixed per-order payment processing fee ($). |
| `DEFAULT_HANDLING_COST` | `2.25` | P&L & gross-margin LTV | Pick/pack/3PL handling cost per order ($). |
| `DEFAULT_COGS_PCT` | `0.28` | Fallback COGS % | Used only for SKUs without an explicit COGS override. |
| `SHOPIFY_STORE_DOMAIN` | *(blank)* | Live Shopify sync | Store hostname only (e.g. `your-brand.myshopify.com`, no `https://`). Also accepts `SHOP_DOMAIN`. |
| `SHOPIFY_ACCESS_TOKEN` | *(blank)* | Live Shopify sync | Custom app Admin API token (`shpat_...`). Masked and never echoed back. |
| `SHOPIFY_API_VERSION` | `2025-01` | Live Shopify sync | Shopify Admin REST API version (`YYYY-MM`). |
| `META_AD_ACCOUNT_ID`, `META_ACCESS_TOKEN` | *(blank)* | Optional ad credentials | Stored masked in `.env`; ad spend can also be edited directly in the CAC Payback tab. |
| `GOOGLE_ADS_CUSTOMER_ID`, `GOOGLE_ADS_DEVELOPER_TOKEN` | *(blank)* | Optional ad credentials | Stored masked in `.env` for reference/future connectors. |
| `TIKTOK_ADVERTISER_ID`, `TIKTOK_ACCESS_TOKEN` | *(blank)* | Optional ad credentials | Stored masked in `.env` for reference/future connectors. |

---

## Live-Mode Setup Steps

### 1. Fastest Path — Shopify Orders CSV Upload
1. In Shopify Admin, go to **Orders → Export → All orders (CSV for Excel/Numbers)** — or download the sample template from **Data Sources (`/data`)**.
2. Open **Data Sources** in Open LTV Analytics, upload the CSV (choose **Replace** or **Append**), and inspect your live cohorts, product journeys, and P&L immediately.
3. Open **P&L & SKU COGS (`/pnl`)** to set your exact landed COGS per SKU and shipping/payment fee defaults.

### 2. Live Shopify Admin API Sync
1. In Shopify Admin, go to **Settings → Apps and sales channels → Develop apps → Create an app**.
2. Under **Configuration → Admin API integration**, grant read-only scopes: `read_orders`, `read_products`, `read_customers`.
3. Install the app and copy the **Admin API access token** (`shpat_...`).
4. Open **Settings (`/settings`)** in Open LTV Analytics, enter your `SHOPIFY_STORE_DOMAIN` (`your-brand.myshopify.com`) and `SHOPIFY_ACCESS_TOKEN`, and click **Save Settings**.
5. Open **Data Sources (`/data`)** and click **Sync Shopify Orders Now**.

### 3. Ad Spend & CAC Payback
- Open **CAC Payback (`/payback`)** to add, edit, or delete channel ad spend entries (`Meta Ads`, `Google Ads`, `TikTok Ads`, etc.). Every edit immediately recalculates channel CAC, breakeven payback day, and P&L contribution margin.

### 4. Optional Python Extras
The default install runs entirely on lightweight DuckDB + NumPy/SciPy. Optional ecosystem extras can be installed when needed:

```bash
# Optional Bayesian CLV cross-checks via PyMC-Marketing
uv pip install -e '.[pymc]'

# Optional dlt incremental warehouse pipeline tooling
uv pip install -e '.[dlt]'
```

---

## Honest Limitations

- **Demo dataset is synthetic:** Out of the box, *Solstice Wellness* is a deterministic synthetic 18-month dataset clearly badged **DEMO DATA** whenever no live API keys are configured.
- **No pooled cross-store benchmarks:** Paid multi-tenant platforms pool anonymized store metrics across thousands of accounts; a self-hosted tool only analyzes your own store's data.
- **Forecasts are statistical estimates, not guarantees:** The 90-day damped Holt-Winters revenue forecast and BG/NBD + Gamma-Gamma CLV projections include uncertainty bands and work best with **6+ months** of repeat order history. Major promo spikes, stockouts, or large ad-spend changes are not modeled automatically.
- **Channel attribution from Shopify orders:** Channel grouping uses Shopify order tags, source, and referring/landing URL parameters; for multi-touch attribution, pair with UTM discipline or a dedicated attribution stack.
- **Manual/CSV ad spend entry by default:** Ad spend is editable directly inside the CAC Payback ledger and stored in DuckDB; automated Meta/Google/TikTok spend pulls are not bundled as background daemons in v1.

---

## Built for the AI Commerce Community

Owning your unit economics and LTV math should be free. Inside the **[AI Commerce Community](https://ai-commerce-community.up.railway.app)**, DTC brand owners and media buyers share open-source commerce tooling, AI creative workflows, and operator playbooks.

👉 **[Join the AI Commerce Community →](https://ai-commerce-community.up.railway.app)**

---

---

## Unlock All 13+ Free E-Commerce Repos & Private AI Agent Skills

This tool is just **1 of 13+ open-source e-commerce SaaS replacements** built by the **[AI Commerce Community](https://ai-commerce-community.up.railway.app)** — covering Creative Analytics, 1st-Party Attribution, Store & Meta Ad Spy, GEO/SEO AI Search, AI Ad Ripper, Creator CRM, Landing Page Builder, MMM Budget Planner, Server-Side Tracking, AI Helpdesk, LTV Cohorts, AI Shopping Agent, and SMS Commerce.

Inside the **[AI Commerce Community](https://ai-commerce-community.up.railway.app)** you get:
- **Every free & member-only e-commerce repo** in one place (with `SKILL.md` agent setups for Claude Code, Antigravity & Cursor)
- **Private agentic ad-creation, AI B-roll, and one-shot creative workflows**
- **50%+ off frontier AI models** and 40+ 8- and 9-figure operators sharing what is working right now

👉 **[Join the AI Commerce Community for all our other repos →](https://ai-commerce-community.up.railway.app)**


## License & Attribution

MIT License — see [LICENSE](LICENSE). Built for the [AI Commerce Community](https://ai-commerce-community.up.railway.app).

Upstream open-source projects and statistical methods credited:
- [`duckdb/duckdb`](https://github.com/duckdb/duckdb) (MIT) — embedded analytical SQL engine powering cohorts, payback, product journeys, and P&L
- [`pymc-labs/pymc-marketing`](https://github.com/pymc-labs/pymc-marketing) (Apache-2.0) — optional Bayesian CLV extra & modeling inspiration
- [`dlt-hub/dlt`](https://github.com/dlt-hub/dlt) (Apache-2.0) — optional incremental warehouse loader extra
- [`fivetran/dbt_shopify`](https://github.com/fivetran/dbt_shopify) (Apache-2.0) — Shopify order/customer cohort modeling reference patterns
- **BG/NBD & Gamma-Gamma CLV math:** Fader, Hardie, and Lee (2005), *"Counting Your Customers the Easy Way: An Alternative to the Pareto/NBD Model"* and *"RFM and CLV: Using Iso-Value Curves for Customer Base Analysis"*
