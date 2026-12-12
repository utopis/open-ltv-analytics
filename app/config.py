"""Configuration, .env management, and secret masking for Open LTV Analytics."""

from __future__ import annotations

import importlib.util
import math
import os
import re
from pathlib import Path
from typing import Any

from dotenv import dotenv_values, load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
ENV_PATH = PROJECT_ROOT / ".env"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"

load_dotenv(ENV_PATH, override=False)

DOMAIN_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9-]{1,63})+$")
API_VERSION_RE = re.compile(r"^\d{4}-\d{2}$")

DEFAULT_COST_SETTINGS: dict[str, float] = {
    "shipping_cost_per_order": 6.50,
    "payment_fee_pct": 0.029,
    "payment_fee_fixed": 0.30,
    "handling_cost_per_order": 2.25,
    "default_cogs_pct": 0.28,
}

MANAGED_ENV_KEYS: list[dict[str, Any]] = [
    {
        "key": "BRAND_NAME",
        "group": "general",
        "label": "Brand Name",
        "secret": False,
        "placeholder": "Solstice Wellness",
        "help": "Store name displayed across dashboards and exported CSV headers.",
    },
    {
        "key": "SHOPIFY_STORE_DOMAIN",
        "group": "shopify",
        "label": "Shopify Store Domain",
        "secret": False,
        "placeholder": "your-brand.myshopify.com",
        "help": "Your .myshopify.com store hostname (without https://).",
    },
    {
        "key": "SHOPIFY_ACCESS_TOKEN",
        "group": "shopify",
        "label": "Shopify Admin Access Token",
        "secret": True,
        "placeholder": "shpat_...",
        "help": "Shopify Admin -> Settings -> Apps -> Develop apps (read_orders, read_products).",
    },
    {
        "key": "SHOPIFY_API_VERSION",
        "group": "shopify",
        "label": "Shopify API Version",
        "secret": False,
        "placeholder": "2025-01",
        "help": "Shopify Admin REST API version in YYYY-MM format.",
    },
    {
        "key": "META_AD_ACCOUNT_ID",
        "group": "ad_platforms",
        "label": "Meta Ad Account ID",
        "secret": False,
        "placeholder": "act_1234567890",
        "help": "Optional Meta Ad Account ID for ad spend tracking.",
    },
    {
        "key": "META_ACCESS_TOKEN",
        "group": "ad_platforms",
        "label": "Meta Marketing API Token",
        "secret": True,
        "placeholder": "EAA...",
        "help": "Optional read-only System User token with ads_read scope.",
    },
    {
        "key": "GOOGLE_ADS_CUSTOMER_ID",
        "group": "ad_platforms",
        "label": "Google Ads Customer ID",
        "secret": False,
        "placeholder": "123-456-7890",
        "help": "Optional 10-digit Google Ads account ID.",
    },
    {
        "key": "GOOGLE_ADS_DEVELOPER_TOKEN",
        "group": "ad_platforms",
        "label": "Google Ads Developer Token",
        "secret": True,
        "placeholder": "dev-token...",
        "help": "Optional Google Ads API Center developer token.",
    },
    {
        "key": "TIKTOK_ADVERTISER_ID",
        "group": "ad_platforms",
        "label": "TikTok Advertiser ID",
        "secret": False,
        "placeholder": "7123456789012345678",
        "help": "Optional TikTok Ads Manager Advertiser ID.",
    },
    {
        "key": "TIKTOK_ACCESS_TOKEN",
        "group": "ad_platforms",
        "label": "TikTok Marketing API Token",
        "secret": True,
        "placeholder": "act...",
        "help": "Optional TikTok Marketing API access token.",
    },
]

SECRET_KEYS = {item["key"] for item in MANAGED_ENV_KEYS if item["secret"]}
ALLOWED_ENV_KEYS = {item["key"] for item in MANAGED_ENV_KEYS}


def get_env(key: str, default: str = "") -> str:
    """Read env value prioritizing process env then local .env file."""
    val = os.getenv(key)
    if val is not None and val != "":
        return val
    if ENV_PATH.exists():
        file_vals = dotenv_values(ENV_PATH)
        fval = file_vals.get(key)
        if fval:
            return str(fval)
    return default


def get_port() -> int:
    try:
        return int(get_env("PORT", "8111"))
    except ValueError:
        return 8111


def get_duckdb_path() -> Path:
    raw = get_env("DUCKDB_PATH", "")
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()
    return (DATA_DIR / "ltv.duckdb").resolve()


def get_brand_name() -> str:
    return get_env("BRAND_NAME", "Solstice Wellness")


def get_shopify_domain() -> str:
    return (get_env("SHOPIFY_STORE_DOMAIN", "") or get_env("SHOP_DOMAIN", "")).strip()


def get_shopify_token() -> str:
    return get_env("SHOPIFY_ACCESS_TOKEN", "").strip()


def get_shopify_api_version() -> str:
    ver = get_env("SHOPIFY_API_VERSION", "2025-01").strip()
    return ver if API_VERSION_RE.match(ver) else "2025-01"


def get_default_cost_settings() -> dict[str, float]:
    def _num(env_key: str, fallback: float, lo: float, hi: float) -> float:
        raw = get_env(env_key, "")
        if not raw:
            return fallback
        try:
            v = float(raw)
            if math.isfinite(v) and lo <= v <= hi:
                return v
        except ValueError:
            pass
        return fallback

    return {
        "shipping_cost_per_order": _num("DEFAULT_SHIPPING_COST", 6.50, 0.0, 200.0),
        "payment_fee_pct": _num("DEFAULT_PAYMENT_FEE_PCT", 0.029, 0.0, 0.25),
        "payment_fee_fixed": _num("DEFAULT_PAYMENT_FEE_FIXED", 0.30, 0.0, 10.0),
        "handling_cost_per_order": _num("DEFAULT_HANDLING_COST", 2.25, 0.0, 100.0),
        "default_cogs_pct": _num("DEFAULT_COGS_PCT", 0.28, 0.0, 0.99),
    }


def mask_value(value: str, is_secret: bool) -> str:
    if not value:
        return ""
    if not is_secret:
        return value
    if len(value) <= 6:
        return "••••••"
    return f"{value[:3]}••••••{value[-4:]}"


def get_masked_settings() -> list[dict[str, Any]]:
    rows = []
    for item in MANAGED_ENV_KEYS:
        key = item["key"]
        raw = get_shopify_domain() if key == "SHOPIFY_STORE_DOMAIN" else get_env(key, "")
        rows.append(
            {
                **item,
                "configured": bool(raw.strip()),
                "masked_value": mask_value(raw.strip(), item["secret"]),
            }
        )
    return rows


def validate_shopify_domain(domain: str) -> str:
    cleaned = domain.strip().lower()
    if cleaned.startswith(("http://", "https://")):
        raise ValueError("SHOPIFY_STORE_DOMAIN must be a hostname only (omit https://).")
    if "/" in cleaned or "?" in cleaned or "#" in cleaned or "@" in cleaned or " " in cleaned:
        raise ValueError("SHOPIFY_STORE_DOMAIN contains invalid characters.")
    if not DOMAIN_RE.match(cleaned):
        raise ValueError("SHOPIFY_STORE_DOMAIN must be a valid domain such as your-brand.myshopify.com.")
    return cleaned


def validate_env_updates(updates: dict[str, Any]) -> dict[str, str]:
    """Validate and sanitize managed .env updates. Raises ValueError on bad input or injection."""
    if not isinstance(updates, dict):
        raise ValueError("Settings payload must be an object.")

    cleaned: dict[str, str] = {}
    for raw_key, v in updates.items():
        # Support SHOP_DOMAIN alias mapping cleanly to SHOPIFY_STORE_DOMAIN
        k = "SHOPIFY_STORE_DOMAIN" if raw_key == "SHOP_DOMAIN" else raw_key
        if k not in ALLOWED_ENV_KEYS:
            raise ValueError(f"Unknown or unsupported setting key: '{raw_key}'.")
        if not isinstance(v, str):
            raise ValueError(f"Setting '{k}' must be a string.")
        if "\n" in v or "\r" in v or "\x00" in v:
            raise ValueError(f"Setting '{k}' cannot contain newline or control characters.")
        if any(ord(ch) < 32 for ch in v):
            raise ValueError(f"Setting '{k}' contains invalid control characters.")

        val = v.strip()
        # Ignore unchanged masked placeholders sent back by the UI
        if "••••••" in val:
            continue

        if len(val) > 512:
            raise ValueError(f"Setting '{k}' exceeds maximum allowed length (512 chars).")

        if k == "BRAND_NAME" and len(val) > 120:
            raise ValueError("BRAND_NAME must be 120 characters or fewer.")

        if k == "SHOPIFY_STORE_DOMAIN" and val:
            val = validate_shopify_domain(val)

        if k == "SHOPIFY_API_VERSION" and val:
            if not API_VERSION_RE.match(val):
                raise ValueError("SHOPIFY_API_VERSION must match YYYY-MM (for example 2025-01).")

        if k in SECRET_KEYS and val:
            if any(ch.isspace() for ch in val):
                raise ValueError(f"Secret setting '{k}' cannot contain whitespace.")

        cleaned[k] = val
    return cleaned


def save_env_settings(updates: dict[str, Any]) -> dict[str, Any]:
    """Persist validated settings into local .env and refresh os.environ without echoing secrets."""
    cleaned = validate_env_updates(updates)

    if not ENV_PATH.exists() and ENV_EXAMPLE_PATH.exists():
        ENV_PATH.write_text(ENV_EXAMPLE_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    existing_lines: list[str] = []
    if ENV_PATH.exists():
        existing_lines = ENV_PATH.read_text(encoding="utf-8").splitlines()

    seen: set[str] = set()
    new_lines: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in cleaned:
                new_lines.append(f"{key}={cleaned[key]}")
                seen.add(key)
                continue
        new_lines.append(line)

    for key, val in cleaned.items():
        if key not in seen:
            new_lines.append(f"{key}={val}")

    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    for key, val in cleaned.items():
        if val:
            os.environ[key] = val
        else:
            os.environ.pop(key, None)
            if key == "SHOPIFY_STORE_DOMAIN":
                os.environ.pop("SHOP_DOMAIN", None)

    return {"updated_keys": sorted(cleaned.keys()), "count": len(cleaned)}


def has_live_api_keys() -> bool:
    """True when live Shopify Admin API credentials are configured."""
    return bool(get_shopify_domain() and get_shopify_token())


def get_integrations_status() -> list[dict[str, Any]]:
    shopify_ready = has_live_api_keys()
    meta_ready = bool(get_env("META_AD_ACCOUNT_ID") and get_env("META_ACCESS_TOKEN"))
    google_ready = bool(get_env("GOOGLE_ADS_CUSTOMER_ID") and get_env("GOOGLE_ADS_DEVELOPER_TOKEN"))
    tiktok_ready = bool(get_env("TIKTOK_ADVERTISER_ID") and get_env("TIKTOK_ACCESS_TOKEN"))
    pymc_installed = importlib.util.find_spec("pymc_marketing") is not None
    dlt_installed = importlib.util.find_spec("dlt") is not None

    return [
        {
            "id": "shopify",
            "name": "Shopify Admin API",
            "category": "Orders & Customers",
            "configured": shopify_ready,
            "status": "connected" if shopify_ready else "demo_fallback",
            "detail": f"Configured for {get_shopify_domain()} (API {get_shopify_api_version()})."
            if shopify_ready
            else "Set SHOPIFY_STORE_DOMAIN and SHOPIFY_ACCESS_TOKEN to pull live store orders.",
            "docs_hint": "Shopify Admin -> Settings -> Apps -> Develop apps -> read_orders, read_products.",
        },
        {
            "id": "duckdb",
            "name": "DuckDB Analytics Warehouse",
            "category": "Storage & SQL Engine",
            "configured": True,
            "status": "ready",
            "detail": f"Embedded analytical database at {get_duckdb_path().name} powering cohort, P&L, and journey SQL.",
            "docs_hint": "Zero-config local analytical warehouse stored under ./data/.",
        },
        {
            "id": "clv_engine",
            "name": "BG/NBD + Gamma-Gamma CLV & Holt-Winters Forecast",
            "category": "Forecasting Engine",
            "configured": True,
            "status": "ready",
            "detail": "Built-in NumPy/SciPy MLE BG/NBD + Gamma-Gamma CLV with bootstrap intervals and 90-day damped Holt-Winters forecast.",
            "docs_hint": "Included in default install; runs locally in milliseconds.",
        },
        {
            "id": "pymc_marketing",
            "name": "PyMC-Marketing CLV (pymc-labs/pymc-marketing)",
            "category": "Optional Bayesian Engine",
            "configured": pymc_installed,
            "status": "ready" if pymc_installed else "optional_extra",
            "detail": "pymc-marketing installed for full Bayesian MCMC CLV cross-checks."
            if pymc_installed
            else "Optional extra: install with `uv pip install -e '.[pymc]'` for MCMC CLV sampling.",
            "docs_hint": "Apache-2.0 — https://github.com/pymc-labs/pymc-marketing",
        },
        {
            "id": "dlt_hub",
            "name": "dlt Pipeline Extra (dlt-hub/dlt)",
            "category": "Optional Pipeline",
            "configured": dlt_installed,
            "status": "ready" if dlt_installed else "optional_extra",
            "detail": "dlt installed for incremental external warehouse pipelines."
            if dlt_installed
            else "Optional extra: install with `uv pip install -e '.[dlt]'` (direct Shopify sync & CSV upload work out of the box).",
            "docs_hint": "Apache-2.0 — https://github.com/dlt-hub/dlt",
        },
        {
            "id": "ad_spend",
            "name": "Ad Spend Tracking (Meta / Google / TikTok)",
            "category": "CAC & Payback",
            "configured": meta_ready or google_ready or tiktok_ready,
            "status": "connected" if (meta_ready or google_ready or tiktok_ready) else "manual_ready",
            "detail": "Ad platform credentials stored; edit or import channel spend anytime in the CAC Payback tab."
            if (meta_ready or google_ready or tiktok_ready)
            else "Track channel ad spend directly in the CAC Payback tab (or configure platform tokens in Settings).",
            "docs_hint": "Ad spend powers CAC, payback curves, breakeven day, and P&L contribution margin.",
        },
    ]
