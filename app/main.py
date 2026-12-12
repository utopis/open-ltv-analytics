"""FastAPI backend + SPA static server for Open LTV Analytics."""

from __future__ import annotations

import csv
import io
import math
import uuid
from contextlib import asynccontextmanager
from datetime import date
from typing import Any, Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from app.analytics import (
    get_cohorts,
    get_overview,
    get_payback,
    get_pnl,
    get_product_journey,
    get_repurchase,
    get_store_summary,
    get_subscriptions_comparison,
)
from app.config import (
    PROJECT_ROOT,
    get_brand_name,
    get_integrations_status,
    get_masked_settings,
    get_port,
    has_live_api_keys,
    save_env_settings,
)
from app.db import Database
from app.forecasting import get_forecast
from app.ingestion import (
    IngestionValidationError,
    ShopifyUpstreamError,
    generate_shopify_csv_template,
    ingest_shopify_csv,
    sync_shopify_orders,
)
from app.seed import DEMO_SEED, seed_demo_database

WEB_DIST = PROJECT_ROOT / "web" / "dist"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB CSV limit


def get_db() -> Database:
    return Database.get_instance()


def _ensure_bootstrapped(db: Database) -> None:
    """Seed deterministic demo store automatically on first run if empty."""
    if db.count_orders() == 0:
        seed_demo_database(db, seed=DEMO_SEED)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = get_db()
    _ensure_bootstrapped(db)
    yield


app = FastAPI(
    title="Open LTV Analytics",
    description="Free self-hosted LTV, cohort retention, CAC payback, product journey, P&L, and forecasting analytics.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Helpers ─────────────────────────────────────────────────────────────
def _rows_to_csv_response(
    rows: list[dict[str, Any]],
    filename: str,
    default_fieldnames: list[str] | None = None,
) -> StreamingResponse:
    buf = io.StringIO()
    fieldnames = list(rows[0].keys()) if rows else (default_fieldnames or [])
    if fieldnames:
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fieldnames})
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _validate_iso_date(raw: str | None, field_name: str) -> str | None:
    if raw is None or raw == "":
        return None
    cleaned = raw.strip()
    try:
        parsed = date.fromisoformat(cleaned)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"Invalid {field_name} '{raw}'. Expected YYYY-MM-DD."
        ) from exc
    return parsed.isoformat()


def _require_finite(val: float, field_name: str) -> float:
    if not math.isfinite(val):
        raise ValueError(f"{field_name} must be a finite number.")
    return val


# ── Pydantic Request Schemas ────────────────────────────────────────────
class AdSpendPayload(BaseModel):
    spend_date: str = Field(..., min_length=10, max_length=10)
    channel: str = Field(..., min_length=1, max_length=64)
    spend: float = Field(..., ge=0.0, le=100_000_000.0)
    notes: str = Field(default="", max_length=250)

    @field_validator("spend_date")
    @classmethod
    def check_date(cls, v: str) -> str:
        try:
            return date.fromisoformat(v.strip()).isoformat()
        except ValueError as exc:
            raise ValueError("spend_date must be YYYY-MM-DD.") from exc

    @field_validator("channel")
    @classmethod
    def check_channel(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("channel cannot be blank.")
        return cleaned

    @field_validator("spend")
    @classmethod
    def check_spend(cls, v: float) -> float:
        return _require_finite(v, "spend")


class SkuCostCreate(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    product_name: str = Field(..., min_length=1, max_length=160)
    category: str = Field(default="Core", max_length=64)
    unit_price: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    cogs: float = Field(..., ge=0.0, le=1_000_000.0)

    @field_validator("sku", "product_name", "category")
    @classmethod
    def check_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("unit_price", "cogs")
    @classmethod
    def check_finite_nums(cls, v: float) -> float:
        return _require_finite(v, "amount")


class SkuCostUpdate(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=160)
    category: str = Field(default="Core", max_length=64)
    unit_price: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    cogs: float = Field(..., ge=0.0, le=1_000_000.0)

    @field_validator("product_name", "category")
    @classmethod
    def check_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("unit_price", "cogs")
    @classmethod
    def check_finite_nums(cls, v: float) -> float:
        return _require_finite(v, "amount")


class CostSettingsUpdate(BaseModel):
    shipping_cost_per_order: float | None = Field(default=None, ge=0.0, le=200.0)
    payment_fee_pct: float | None = Field(default=None, ge=0.0, le=0.25)
    payment_fee_fixed: float | None = Field(default=None, ge=0.0, le=10.0)
    handling_cost_per_order: float | None = Field(default=None, ge=0.0, le=100.0)
    default_cogs_pct: float | None = Field(default=None, ge=0.0, le=0.99)

    @field_validator(
        "shipping_cost_per_order",
        "payment_fee_pct",
        "payment_fee_fixed",
        "handling_cost_per_order",
        "default_cogs_pct",
    )
    @classmethod
    def check_finite_opt(cls, v: float | None) -> float | None:
        if v is not None:
            return _require_finite(v, "cost setting")
        return v


class ShopifySyncRequest(BaseModel):
    mode: Literal["replace", "append"] = "replace"
    max_pages: int = Field(default=10, ge=1, le=50)
    created_at_min: str | None = None

    @field_validator("created_at_min")
    @classmethod
    def check_created_at_min(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        try:
            date.fromisoformat(v.strip()[:10])
        except ValueError as exc:
            raise ValueError("created_at_min must begin with YYYY-MM-DD.") from exc
        return v.strip()


class SettingsUpdate(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


# ── Health & Overview ───────────────────────────────────────────────────
@app.get("/api/health")
def health() -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    summary = get_store_summary(db)
    live_keys = has_live_api_keys()
    return {
        "status": "ok",
        "service": "open-ltv-analytics",
        "version": "0.1.0",
        "port": get_port(),
        "brand_name": get_brand_name(),
        "live_keys_configured": live_keys,
        "is_demo_data": (not live_keys) or (summary["data_source"] == "demo"),
        "data_source": summary["data_source"],
        "order_count": summary["order_count"],
        "customer_count": summary["customer_count"],
        "min_date": summary["min_date"],
        "max_date": summary["max_date"],
    }


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    return get_overview(db)


# ── Cohorts & Retention Heatmap ─────────────────────────────────────────
@app.get("/api/cohorts")
def cohorts(
    metric: Literal["revenue_ltv", "margin_ltv", "retention_pct"] = Query(default="revenue_ltv"),
    channel: str | None = Query(default=None),
    order_type: Literal["all", "subscription", "one_time"] = Query(default="all"),
    format: Literal["json", "csv"] = Query(default="json"),
):
    db = get_db()
    _ensure_bootstrapped(db)
    data = get_cohorts(db, metric=metric, channel=channel, order_type=order_type)
    if format == "csv":
        flat = []
        for c in data["cohorts"]:
            vals = c[metric]
            flat.append(
                {
                    "cohort_month": c["cohort_month"],
                    "customers": c["customers"],
                    "metric": metric,
                    "day_0": vals["0"],
                    "day_30": vals["30"],
                    "day_60": vals["60"],
                    "day_90": vals["90"],
                    "day_180": vals["180"],
                    "day_365": vals["365"],
                }
            )
        return _rows_to_csv_response(
            flat,
            f"ltv_cohorts_{metric}.csv",
            default_fieldnames=[
                "cohort_month",
                "customers",
                "metric",
                "day_0",
                "day_30",
                "day_60",
                "day_90",
                "day_180",
                "day_365",
            ],
        )
    return data


# ── CAC Payback & Ad Spend CRUD ─────────────────────────────────────────
@app.get("/api/payback")
def payback(
    group_by: Literal["channel", "cohort"] = Query(default="channel"),
    format: Literal["json", "csv"] = Query(default="json"),
):
    db = get_db()
    _ensure_bootstrapped(db)
    data = get_payback(db, group_by=group_by)
    if format == "csv":
        flat = [
            {
                "group": g["group"],
                "customers": g["customers"],
                "total_ad_spend": g["total_ad_spend"],
                "cac": g["cac"],
                "breakeven_day": g["breakeven_day"],
                "revenue_ltv_90d": g["revenue_ltv_90d"],
                "margin_ltv_90d": g["margin_ltv_90d"],
                "margin_ltv_180d": g["margin_ltv_180d"],
                "margin_ltv_365d": g["margin_ltv_365d"],
                "ltv_cac_90d": g["ltv_cac_90d"],
                "ltv_cac_180d": g["ltv_cac_180d"],
                "ltv_cac_365d": g["ltv_cac_365d"],
            }
            for g in data["groups"]
        ]
        return _rows_to_csv_response(
            flat,
            f"cac_payback_{group_by}.csv",
            default_fieldnames=[
                "group",
                "customers",
                "total_ad_spend",
                "cac",
                "breakeven_day",
                "revenue_ltv_90d",
                "margin_ltv_90d",
                "margin_ltv_180d",
                "margin_ltv_365d",
                "ltv_cac_90d",
                "ltv_cac_180d",
                "ltv_cac_365d",
            ],
        )
    return data


@app.get("/api/ad-spend")
def list_ad_spend(
    channel: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    limit: int = Query(default=250, ge=1, le=5000),
    format: Literal["json", "csv"] = Query(default="json"),
):
    sd = _validate_iso_date(start_date, "start_date")
    ed = _validate_iso_date(end_date, "end_date")
    if sd and ed and sd > ed:
        raise HTTPException(status_code=400, detail="start_date cannot be after end_date.")
    db = get_db()
    _ensure_bootstrapped(db)
    rows = db.list_ad_spend(channel=channel if channel and channel != "all" else None, start_date=sd, end_date=ed, limit=limit)
    if format == "csv":
        return _rows_to_csv_response(
            rows,
            "ad_spend.csv",
            default_fieldnames=["id", "spend_date", "channel", "spend", "notes", "data_source"],
        )
    return {"items": rows, "count": len(rows)}


@app.post("/api/ad-spend", status_code=201)
def create_ad_spend(payload: AdSpendPayload) -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    spend_id = f"spd_{uuid.uuid4().hex[:10]}"
    item = db.create_ad_spend(
        spend_id=spend_id,
        spend_date=payload.spend_date,
        channel=payload.channel,
        spend=payload.spend,
        notes=payload.notes.strip(),
        data_source="manual",
    )
    return {"status": "ok", "item": item}


@app.put("/api/ad-spend/{spend_id}")
def update_ad_spend(spend_id: str, payload: AdSpendPayload) -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    item = db.update_ad_spend(
        spend_id=spend_id,
        spend_date=payload.spend_date,
        channel=payload.channel,
        spend=payload.spend,
        notes=payload.notes.strip(),
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Ad spend record not found.")
    return {"status": "ok", "item": item}


@app.delete("/api/ad-spend/{spend_id}")
def delete_ad_spend(spend_id: str) -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    deleted = db.delete_ad_spend(spend_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Ad spend record not found.")
    return {"status": "ok", "deleted": spend_id}


# ── Repurchase & Time-Between-Orders ────────────────────────────────────
@app.get("/api/repurchase")
def repurchase(format: Literal["json", "csv"] = Query(default="json")):
    db = get_db()
    _ensure_bootstrapped(db)
    data = get_repurchase(db)
    if format == "csv":
        return _rows_to_csv_response(
            data["histogram"],
            "time_between_orders.csv",
            default_fieldnames=[
                "bucket",
                "min_days",
                "max_days",
                "first_to_second_count",
                "first_to_second_pct",
                "second_to_third_count",
                "second_to_third_pct",
            ],
        )
    return data


# ── Product Journey (1st -> 2nd Order) ──────────────────────────────────
@app.get("/api/product-journey")
def product_journey(
    min_customers: int = Query(default=1, ge=1, le=10000),
    format: Literal["json", "csv"] = Query(default="json"),
):
    db = get_db()
    _ensure_bootstrapped(db)
    data = get_product_journey(db, min_customers=min_customers)
    if format == "csv":
        return _rows_to_csv_response(
            data["transitions"],
            "product_journey_1st_to_2nd.csv",
            default_fieldnames=[
                "first_sku",
                "first_product",
                "second_sku",
                "second_product",
                "customers",
                "transition_pct",
                "avg_days_between",
                "avg_second_order_rev",
            ],
        )
    return data


# ── Subscription vs One-Time Cohorts ────────────────────────────────────
@app.get("/api/subscriptions")
def subscriptions(format: Literal["json", "csv"] = Query(default="json")):
    db = get_db()
    _ensure_bootstrapped(db)
    data = get_subscriptions_comparison(db)
    if format == "csv":
        return _rows_to_csv_response(
            data["monthly_cohorts"],
            "subscription_vs_onetime_cohorts.csv",
            default_fieldnames=[
                "cohort_month",
                "sub_customers",
                "onetime_customers",
                "sub_share_pct",
                "sub_rev_ltv_90d",
                "onetime_rev_ltv_90d",
                "sub_margin_ltv_90d",
                "onetime_margin_ltv_90d",
            ],
        )
    return data


# ── Daily / Monthly P&L, SKU COGS & Cost Settings ───────────────────────
@app.get("/api/pnl")
def pnl(
    granularity: Literal["daily", "monthly"] = Query(default="monthly"),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    format: Literal["json", "csv"] = Query(default="json"),
):
    sd = _validate_iso_date(start_date, "start_date")
    ed = _validate_iso_date(end_date, "end_date")
    if sd and ed and sd > ed:
        raise HTTPException(status_code=400, detail="start_date cannot be after end_date.")
    db = get_db()
    _ensure_bootstrapped(db)
    data = get_pnl(db, granularity=granularity, start_date=sd, end_date=ed)
    if format == "csv":
        return _rows_to_csv_response(
            data["rows"],
            f"pnl_{granularity}.csv",
            default_fieldnames=[
                "period",
                "orders",
                "new_customers",
                "repeat_orders",
                "gross_revenue",
                "discounts",
                "refunds",
                "net_revenue",
                "shipping_revenue",
                "cogs",
                "shipping_cost",
                "payment_fees",
                "handling_cost",
                "gross_profit",
                "ad_spend",
                "contribution_margin",
                "contribution_margin_pct",
                "mer",
            ],
        )
    return data


@app.get("/api/sku-costs")
def list_sku_costs(format: Literal["json", "csv"] = Query(default="json")):
    db = get_db()
    _ensure_bootstrapped(db)
    rows = db.list_sku_costs()
    if format == "csv":
        return _rows_to_csv_response(
            rows,
            "sku_cogs.csv",
            default_fieldnames=[
                "sku",
                "product_name",
                "category",
                "unit_price",
                "cogs",
                "gross_margin_pct",
                "units_sold",
                "total_revenue",
                "has_custom_cogs",
            ],
        )
    return {"items": rows, "count": len(rows)}


@app.post("/api/sku-costs", status_code=201)
def create_sku_cost(payload: SkuCostCreate) -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    item = db.upsert_sku_cost(
        sku=payload.sku,
        product_name=payload.product_name,
        category=payload.category,
        unit_price=payload.unit_price,
        cogs=payload.cogs,
    )
    return {"status": "ok", "item": item}


@app.put("/api/sku-costs/{sku}")
def update_sku_cost(sku: str, payload: SkuCostUpdate) -> dict[str, Any]:
    cleaned_sku = sku.strip()
    if not cleaned_sku or len(cleaned_sku) > 64:
        raise HTTPException(status_code=400, detail="Invalid SKU.")
    db = get_db()
    _ensure_bootstrapped(db)
    item = db.upsert_sku_cost(
        sku=cleaned_sku,
        product_name=payload.product_name,
        category=payload.category,
        unit_price=payload.unit_price,
        cogs=payload.cogs,
    )
    return {"status": "ok", "item": item}


@app.delete("/api/sku-costs/{sku}")
def delete_sku_cost(sku: str) -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    deleted = db.delete_sku_cost(sku.strip())
    if not deleted:
        raise HTTPException(status_code=404, detail="SKU cost record not found.")
    return {"status": "ok", "deleted": sku.strip()}


@app.get("/api/cost-settings")
def read_cost_settings() -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    return {"cost_settings": db.get_cost_settings()}


@app.put("/api/cost-settings")
def put_cost_settings(payload: CostSettingsUpdate) -> dict[str, Any]:
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="Provide at least one cost setting to update.")
    db = get_db()
    _ensure_bootstrapped(db)
    updated = db.update_cost_settings(updates)
    return {"status": "ok", "cost_settings": updated}


# ── 90-Day Revenue & BG/NBD + Gamma-Gamma CLV Forecast ──────────────────
@app.get("/api/forecast")
def forecast(
    horizon_days: int = Query(default=90, ge=14, le=180),
    table: Literal["revenue", "clv"] = Query(default="clv"),
    format: Literal["json", "csv"] = Query(default="json"),
):
    db = get_db()
    _ensure_bootstrapped(db)
    data = get_forecast(db, horizon_days=horizon_days)
    if format == "csv":
        if table == "revenue":
            return _rows_to_csv_response(
                data["revenue_forecast"]["series"],
                f"revenue_forecast_{horizon_days}d.csv",
                default_fieldnames=[
                    "date",
                    "is_forecast",
                    "actual_revenue",
                    "forecast_revenue",
                    "lower_80",
                    "upper_80",
                    "lower_95",
                    "upper_95",
                ],
            )
        return _rows_to_csv_response(
            data["clv_model"]["cohorts"],
            "clv_cohort_forecast_bgnbd_gg.csv",
            default_fieldnames=[
                "cohort_month",
                "customers",
                "historical_ltv",
                "predicted_incremental_90d",
                "predicted_ltv_90d",
                "predicted_ltv_90d_p10",
                "predicted_ltv_90d_p90",
                "predicted_ltv_365d",
                "predicted_ltv_365d_p10",
                "predicted_ltv_365d_p90",
                "predicted_margin_ltv_365d",
                "expected_orders_next_90d",
            ],
        )
    return data


# ── Data Sources (Demo Reset, CSV Upload, Shopify Sync) ─────────────────
@app.get("/api/data/template")
def download_csv_template() -> StreamingResponse:
    content = generate_shopify_csv_template()
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="shopify_orders_template.csv"'},
    )


@app.post("/api/data/upload-csv")
async def upload_shopify_csv(
    file: UploadFile = File(...),
    mode: str = Form(default="replace"),
) -> dict[str, Any]:
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="CSV file exceeds maximum 20 MB limit.")
    db = get_db()
    try:
        res = ingest_shopify_csv(db, raw, mode=mode)
    except IngestionValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return res


@app.post("/api/data/sync-shopify")
def trigger_shopify_sync(req: ShopifySyncRequest | None = None) -> dict[str, Any]:
    body = req or ShopifySyncRequest()
    db = get_db()
    try:
        return sync_shopify_orders(
            db,
            mode=body.mode,
            max_pages=body.max_pages,
            created_at_min=body.created_at_min,
        )
    except IngestionValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ShopifyUpstreamError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/api/data/reset-demo")
def reset_demo() -> dict[str, Any]:
    db = get_db()
    return seed_demo_database(db, seed=DEMO_SEED)


# ── Settings & Integrations ─────────────────────────────────────────────
@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    db = get_db()
    _ensure_bootstrapped(db)
    return {
        "settings": get_masked_settings(),
        "integrations": get_integrations_status(),
        "cost_settings": db.get_cost_settings(),
        "live_keys_configured": has_live_api_keys(),
    }


@app.post("/api/settings")
def update_settings(req: SettingsUpdate) -> dict[str, Any]:
    try:
        res = save_env_settings(req.values)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db = get_db()
    _ensure_bootstrapped(db)
    return {
        "status": "ok",
        **res,
        "settings": get_masked_settings(),
        "integrations": get_integrations_status(),
        "live_keys_configured": has_live_api_keys(),
    }


# ── Frontend Static SPA Serving ─────────────────────────────────────────
if (WEB_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    index_file = WEB_DIST / "index.html"
    if full_path:
        candidate = (WEB_DIST / full_path).resolve()
        if candidate.is_relative_to(WEB_DIST.resolve()) and candidate.is_file():
            return FileResponse(candidate)
    if index_file.is_file():
        return FileResponse(index_file)
    return PlainTextResponse(
        "Frontend not built yet. Run `cd web && npm install && npm run build` or `./start.sh`.",
        status_code=503,
    )
