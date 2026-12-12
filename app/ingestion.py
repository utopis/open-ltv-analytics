"""Shopify Orders CSV upload parser and live Shopify Admin API sync."""

from __future__ import annotations

import csv
import io
import math
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import (
    get_shopify_api_version,
    get_shopify_domain,
    get_shopify_token,
    validate_shopify_domain,
)
from app.db import Database


class IngestionValidationError(ValueError):
    """Raised on invalid CSV uploads or missing/invalid credentials (maps to HTTP 400)."""


class ShopifyUpstreamError(RuntimeError):
    """Raised on upstream Shopify Admin API failures (maps to HTTP 401/403/429/502, never 500)."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


SUBSCRIPTION_KEYWORDS = (
    "subscription",
    "recurring",
    "recharge",
    "skio",
    "loop",
    "stay.ai",
    "appstle",
    "selling_plan",
    "auto-renew",
)


def _normalize_header(h: str) -> str:
    return re.sub(r"\s+", " ", h.strip().lower())


def _parse_float(raw: Any, default: float = 0.0, field_name: str = "value") -> float:
    if raw is None:
        return default
    s = str(raw).strip().replace(",", "").replace("$", "")
    if not s:
        return default
    try:
        v = float(s)
    except ValueError as exc:
        raise IngestionValidationError(f"Invalid numeric value '{raw}' for {field_name}.") from exc
    if not math.isfinite(v):
        raise IngestionValidationError(f"Non-finite numeric value for {field_name}.")
    return v


def _parse_int(raw: Any, default: int = 1, field_name: str = "quantity") -> int:
    v = _parse_float(raw, default=float(default), field_name=field_name)
    if v < 0:
        raise IngestionValidationError(f"{field_name} cannot be negative.")
    return max(1, int(round(v)))


def _parse_timestamp(raw: str) -> datetime:
    cleaned = raw.strip()
    if not cleaned:
        raise IngestionValidationError("Order created_at / date cannot be empty.")
    # Handle Shopify format like "2026-05-12 14:22:01 -0700" or ISO-8601
    iso_candidate = cleaned.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso_candidate)
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except ValueError:
        pass
    for fmt in (
        "%Y-%m-%d %H:%M:%S %z",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%m/%d/%Y %H:%M",
        "%m/%d/%Y",
    ):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
        except ValueError:
            continue
    raise IngestionValidationError(f"Unrecognized date/timestamp format: '{cleaned}'. Use YYYY-MM-DD or ISO-8601.")


def _infer_channel(raw_channel: str, tags: str = "", referring_site: str = "") -> str:
    combined = f"{raw_channel} {tags} {referring_site}".lower()
    if any(k in combined for k in ("meta", "facebook", "fb_", "fbclid", "instagram", "ig_")):
        return "Meta Ads"
    if any(k in combined for k in ("google", "gclid", "adwords", "pmax", "youtube")):
        return "Google Ads"
    if any(k in combined for k in ("tiktok", "ttclid")):
        return "TikTok Ads"
    if raw_channel.strip() and raw_channel.strip().lower() not in ("web", "shopify", "online store", "pos", "direct", "organic"):
        return raw_channel.strip()[:48]
    return "Organic / Direct"


def _infer_subscription(raw_flag: str, tags: str = "") -> bool:
    rf = raw_flag.strip().lower()
    if rf in ("true", "1", "yes", "y", "subscription", "recurring"):
        return True
    if rf in ("false", "0", "no", "n", "one_time", "one-time"):
        return False
    tl = tags.lower()
    return any(kw in tl for kw in SUBSCRIPTION_KEYWORDS)


def generate_shopify_csv_template() -> str:
    """Return a clean Shopify Orders CSV template ready for download and upload."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Name",
            "Email",
            "Created at",
            "Subtotal",
            "Shipping",
            "Total",
            "Discount Amount",
            "Refunded Amount",
            "Lineitem quantity",
            "Lineitem name",
            "Lineitem price",
            "Lineitem sku",
            "Tags",
            "Source",
        ]
    )
    sample_rows = [
        ["#2001", "alex@example.com", "2026-01-15 10:12:00 -0500", "42.00", "5.95", "47.95", "0.00", "0.00", "1", "Daily Electrolytes (30-Pack)", "42.00", "SOL-HYD-30", "meta_ads", "Meta Ads"],
        ["#2002", "jordan@example.com", "2026-01-18 14:30:00 -0500", "86.40", "0.00", "86.40", "9.60", "0.00", "1", "Morning Ritual Starter Kit", "96.00", "SOL-BND-01", "subscription, google_ads", "Google Ads"],
        ["#2003", "alex@example.com", "2026-02-20 09:45:00 -0500", "74.00", "0.00", "74.00", "0.00", "0.00", "1", "Daily Electrolytes (60-Pack)", "74.00", "SOL-HYD-60", "repeat", "Meta Ads"],
        ["#2004", "jordan@example.com", "2026-02-18 08:15:00 -0500", "66.60", "0.00", "66.60", "7.40", "0.00", "1", "Daily Electrolytes (60-Pack)", "74.00", "SOL-HYD-60", "subscription, recurring", "Google Ads"],
    ]
    writer.writerows(sample_rows)
    return buf.getvalue()


def ingest_shopify_csv(
    db: Database, raw_bytes: bytes, mode: str = "replace"
) -> dict[str, Any]:
    """Parse a Shopify Orders CSV export and persist into DuckDB."""
    if mode not in ("replace", "append"):
        raise IngestionValidationError("Upload mode must be 'replace' or 'append'.")
    if not raw_bytes or not raw_bytes.strip():
        raise IngestionValidationError("Uploaded CSV file is empty.")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise IngestionValidationError("CSV file must be valid UTF-8 encoded text.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise IngestionValidationError("CSV file is missing a header row.")

    col_map = {_normalize_header(h): h for h in reader.fieldnames if h}

    def _pick(row: dict[str, str], aliases: tuple[str, ...]) -> str:
        for a in aliases:
            orig = col_map.get(a)
            if orig is not None and row.get(orig) is not None:
                return str(row[orig]).strip()
        return ""

    has_order_col = any(a in col_map for a in ("name", "order id", "order_id", "order number", "order_number"))
    has_date_col = any(a in col_map for a in ("created at", "created_at", "order date", "order_date", "date"))
    has_customer_col = any(a in col_map for a in ("email", "customer email", "customer_email", "customer id", "customer_id"))
    if not (has_order_col and has_date_col and has_customer_col):
        raise IngestionValidationError(
            "CSV must include order ID ('Name' or 'order_id'), date ('Created at' or 'order_date'), "
            "and customer ('Email' or 'customer_id') columns."
        )

    orders_by_id: dict[str, dict[str, Any]] = {}
    items_by_order: dict[str, list[dict[str, Any]]] = {}

    row_count = 0
    for idx, row in enumerate(reader, start=2):
        if not any(str(v or "").strip() for v in row.values()):
            continue
        row_count += 1
        order_num = _pick(row, ("name", "order_number", "order number", "order_id", "order id"))
        if not order_num:
            raise IngestionValidationError(f"Row {idx} is missing an order identifier ('Name' / 'order_id').")
        oid = f"csv_{re.sub(r'[^a-zA-Z0-9_-]+', '_', order_num)}"

        # Multi-line Shopify CSV exports repeat Name and omit order-level fields on subsequent lines
        if oid not in orders_by_id:
            raw_dt = _pick(row, ("created at", "created_at", "order date", "order_date", "date"))
            created_ts = _parse_timestamp(raw_dt)
            email = _pick(row, ("email", "customer email", "customer_email", "customer id", "customer_id")).lower()
            if not email:
                raise IngestionValidationError(f"Row {idx} (order {order_num}) is missing customer email/ID.")
            cust_id = f"cust_{re.sub(r'[^a-z0-9]+', '_', email)[:48]}"

            tags = _pick(row, ("tags", "order tags"))
            source = _pick(row, ("channel", "source", "utm_source", "acquisition_channel"))
            sub_raw = _pick(row, ("is_subscription", "subscription"))

            subtotal = _parse_float(_pick(row, ("subtotal", "gross_revenue", "subtotal_price")), 0.0, "Subtotal")
            discounts = abs(_parse_float(_pick(row, ("discount amount", "discounts", "total_discounts")), 0.0, "Discount Amount"))
            refunds = abs(_parse_float(_pick(row, ("refunded amount", "refunds")), 0.0, "Refunded Amount"))
            shipping = max(0.0, _parse_float(_pick(row, ("shipping", "shipping_revenue")), 0.0, "Shipping"))
            total_val = _parse_float(_pick(row, ("total", "net_revenue", "total_price")), 0.0, "Total")

            # Gross revenue before discounts
            gross_rev = subtotal + discounts if subtotal > 0 else max(total_val - shipping + discounts, 0.0)
            net_rev = max(gross_rev - discounts - refunds, 0.0)

            orders_by_id[oid] = {
                "order_id": oid,
                "order_number": order_num,
                "customer_id": cust_id,
                "customer_email": email,
                "order_date": created_ts.date(),
                "created_at": created_ts,
                "channel": _infer_channel(source, tags),
                "is_subscription": _infer_subscription(sub_raw, tags),
                "gross_revenue": round(gross_rev, 2),
                "discounts": round(discounts, 2),
                "refunds": round(refunds, 2),
                "shipping_revenue": round(shipping, 2),
                "net_revenue": round(net_rev, 2),
                "data_source": "csv",
            }
            items_by_order[oid] = []

        # Line item parsing
        item_name = _pick(row, ("lineitem name", "product_name", "product", "item_name")) or "Store Product"
        raw_sku = _pick(row, ("lineitem sku", "sku", "product_sku"))
        sku = raw_sku if raw_sku else re.sub(r"[^A-Z0-9-]+", "-", item_name.upper()).strip("-")[:24] or "SKU-DEFAULT"
        qty = _parse_int(_pick(row, ("lineitem quantity", "quantity", "qty")), 1, "Lineitem quantity")
        uprice = max(0.0, _parse_float(_pick(row, ("lineitem price", "unit_price", "price")), 0.0, "Lineitem price"))
        if uprice == 0.0 and orders_by_id[oid]["gross_revenue"] > 0 and not items_by_order[oid]:
            uprice = round(orders_by_id[oid]["gross_revenue"] / qty, 2)

        items_by_order[oid].append(
            {
                "id": f"{oid}_itm_{len(items_by_order[oid]) + 1}",
                "order_id": oid,
                "sku": sku,
                "product_name": item_name,
                "quantity": qty,
                "unit_price": round(uprice, 2),
                "line_revenue": round(qty * uprice, 2),
            }
        )

    if not orders_by_id:
        raise IngestionValidationError("No valid order rows found in uploaded CSV.")

    # Fill gross_revenue from items if order subtotal/total columns were blank
    for oid, ord_rec in orders_by_id.items():
        if ord_rec["gross_revenue"] == 0.0 and items_by_order[oid]:
            gross = sum(i["line_revenue"] for i in items_by_order[oid])
            ord_rec["gross_revenue"] = round(gross, 2)
            ord_rec["net_revenue"] = round(max(gross - ord_rec["discounts"] - ord_rec["refunds"], 0.0), 2)

    if mode == "replace":
        db.clear_store_data(include_ad_spend=False, include_sku_costs=False)

    order_tuples = [
        (
            o["order_id"],
            o["order_number"],
            o["customer_id"],
            o["customer_email"],
            o["order_date"],
            o["created_at"],
            o["channel"],
            o["is_subscription"],
            o["gross_revenue"],
            o["discounts"],
            o["refunds"],
            o["shipping_revenue"],
            o["net_revenue"],
            "csv",
        )
        for o in orders_by_id.values()
    ]
    item_tuples = [
        (
            i["id"],
            i["order_id"],
            i["sku"],
            i["product_name"],
            i["quantity"],
            i["unit_price"],
            i["line_revenue"],
        )
        for items in items_by_order.values()
        for i in items
    ]

    if mode == "append":
        ids = list(orders_by_id.keys())
        placeholders = ",".join("?" for _ in ids)
        db.execute(f"DELETE FROM order_items WHERE order_id IN ({placeholders})", ids)
        db.execute(f"DELETE FROM orders WHERE order_id IN ({placeholders})", ids)

    db.bulk_insert(
        "orders",
        [
            "order_id",
            "order_number",
            "customer_id",
            "customer_email",
            "order_date",
            "created_at",
            "channel",
            "is_subscription",
            "gross_revenue",
            "discounts",
            "refunds",
            "shipping_revenue",
            "net_revenue",
            "data_source",
        ],
        order_tuples,
    )
    db.bulk_insert(
        "order_items",
        ["id", "order_id", "sku", "product_name", "quantity", "unit_price", "line_revenue"],
        item_tuples,
    )

    db.set_meta("data_source", "csv")
    db.set_meta("last_synced_at", datetime.now(timezone.utc).isoformat())

    unique_customers = len({o["customer_id"] for o in orders_by_id.values()})
    return {
        "status": "ok",
        "mode": mode,
        "data_source": "csv",
        "rows_parsed": row_count,
        "orders_imported": len(order_tuples),
        "line_items_imported": len(item_tuples),
        "customers_imported": unique_customers,
    }


def _extract_next_page_url(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for part in link_header.split(","):
        if 'rel="next"' in part:
            m = re.search(r"<([^>]+)>", part)
            if m:
                return m.group(1)
    return None


def sync_shopify_orders(
    db: Database,
    mode: str = "replace",
    max_pages: int = 10,
    created_at_min: str | None = None,
) -> dict[str, Any]:
    """Sync live orders from Shopify Admin REST API. Raises 4xx or 502 errors on failure."""
    if mode not in ("replace", "append"):
        raise IngestionValidationError("Sync mode must be 'replace' or 'append'.")

    domain = get_shopify_domain()
    token = get_shopify_token()
    if not domain or not token:
        raise IngestionValidationError(
            "Shopify Admin API is not configured. Set SHOPIFY_STORE_DOMAIN and SHOPIFY_ACCESS_TOKEN in Settings."
        )
    try:
        domain = validate_shopify_domain(domain)
    except ValueError as exc:
        raise IngestionValidationError(str(exc)) from exc

    api_version = get_shopify_api_version()
    url: str | None = f"https://{domain}/admin/api/{api_version}/orders.json"
    params: dict[str, Any] | None = {
        "status": "any",
        "limit": 250,
    }
    if created_at_min:
        params["created_at_min"] = created_at_min

    headers = {
        "X-Shopify-Access-Token": token,
        "Accept": "application/json",
    }

    fetched_orders: list[dict[str, Any]] = []
    pages_fetched = 0

    try:
        with httpx.Client(timeout=20.0) as client:
            while url and pages_fetched < max(1, min(max_pages, 50)):
                resp = client.get(url, headers=headers, params=params)
                params = None  # pagination URL already contains page_info query
                if resp.status_code in (401, 403):
                    raise ShopifyUpstreamError(
                        f"Shopify rejected credentials (HTTP {resp.status_code}). Verify SHOPIFY_ACCESS_TOKEN and read_orders scope.",
                        status_code=resp.status_code,
                    )
                if resp.status_code == 404:
                    raise ShopifyUpstreamError(
                        f"Shopify store or API version not found (HTTP 404) for '{domain}'.",
                        status_code=400,
                    )
                if resp.status_code == 429:
                    raise ShopifyUpstreamError(
                        "Shopify API rate limit reached (HTTP 429). Retry shortly.",
                        status_code=429,
                    )
                if resp.status_code >= 400:
                    raise ShopifyUpstreamError(
                        f"Shopify Admin API returned HTTP {resp.status_code}.",
                        status_code=502,
                    )
                try:
                    payload = resp.json()
                except ValueError as exc:
                    raise ShopifyUpstreamError("Shopify returned invalid JSON response.", status_code=502) from exc

                batch = payload.get("orders")
                if not isinstance(batch, list):
                    raise ShopifyUpstreamError("Unexpected Shopify orders payload structure.", status_code=502)
                fetched_orders.extend(batch)
                pages_fetched += 1
                url = _extract_next_page_url(resp.headers.get("Link"))
    except ShopifyUpstreamError:
        raise
    except httpx.TimeoutException as exc:
        raise ShopifyUpstreamError(f"Timed out connecting to Shopify store '{domain}'.", status_code=502) from exc
    except httpx.HTTPError as exc:
        raise ShopifyUpstreamError(f"Unable to reach Shopify store '{domain}': {exc}", status_code=502) from exc

    if not fetched_orders:
        return {
            "status": "ok",
            "mode": mode,
            "data_source": "shopify",
            "pages_fetched": pages_fetched,
            "orders_imported": 0,
            "line_items_imported": 0,
            "customers_imported": 0,
        }

    order_tuples: list[tuple[Any, ...]] = []
    item_tuples: list[tuple[Any, ...]] = []
    seen_ids: list[str] = []
    seen_customers: set[str] = set()

    for o in fetched_orders:
        oid = f"shp_{o.get('id')}"
        if not o.get("id"):
            continue
        seen_ids.append(oid)
        onum = str(o.get("name") or f"#{o.get('order_number', oid)}")
        cust = o.get("customer") or {}
        email = str(o.get("email") or cust.get("email") or f"guest_{oid}@shopify.local").strip().lower()
        cust_id = f"shp_cust_{cust['id']}" if cust.get("id") else f"cust_{re.sub(r'[^a-z0-9]+', '_', email)[:48]}"
        seen_customers.add(cust_id)

        created_ts = _parse_timestamp(str(o.get("created_at") or datetime.now(timezone.utc).isoformat()))
        tags = str(o.get("tags") or "")
        referring = str(o.get("referring_site") or "") + " " + str(o.get("landing_site") or "")
        source_name = str(o.get("source_name") or "")
        channel = _infer_channel(source_name, tags, referring)

        # Check selling_plan_allocation on line items or subscription tags
        line_items = o.get("line_items") or []
        has_selling_plan = any(li.get("selling_plan_allocation") for li in line_items if isinstance(li, dict))
        is_sub = has_selling_plan or _infer_subscription("", tags)

        subtotal = _parse_float(o.get("subtotal_price"), 0.0, "subtotal_price")
        discounts = abs(_parse_float(o.get("total_discounts"), 0.0, "total_discounts"))
        shipping_lines = o.get("shipping_lines") or []
        shipping_rev = sum(_parse_float(sl.get("price"), 0.0, "shipping") for sl in shipping_lines if isinstance(sl, dict))

        # Sum refunds from refund transactions or refund_line_items
        refund_amt = 0.0
        for ref in o.get("refunds") or []:
            if not isinstance(ref, dict):
                continue
            txns = ref.get("transactions") or []
            if txns:
                refund_amt += sum(abs(_parse_float(t.get("amount"), 0.0, "refund")) for t in txns if isinstance(t, dict))
            else:
                rlis = ref.get("refund_line_items") or []
                refund_amt += sum(abs(_parse_float(rli.get("subtotal"), 0.0, "refund")) for rli in rlis if isinstance(rli, dict))

        gross_rev = round(subtotal + discounts, 2)
        net_rev = round(max(gross_rev - discounts - refund_amt, 0.0), 2)

        order_tuples.append(
            (
                oid,
                onum,
                cust_id,
                email,
                created_ts.date(),
                created_ts,
                channel,
                is_sub,
                gross_rev,
                round(discounts, 2),
                round(refund_amt, 2),
                round(shipping_rev, 2),
                net_rev,
                "shopify",
            )
        )

        for idx, li in enumerate(line_items, start=1):
            if not isinstance(li, dict):
                continue
            title = str(li.get("title") or li.get("name") or "Shopify Product")
            sku = str(li.get("sku") or "").strip() or re.sub(r"[^A-Z0-9-]+", "-", title.upper()).strip("-")[:24] or "SKU-SHOP"
            qty = max(1, int(li.get("quantity") or 1))
            uprice = max(0.0, _parse_float(li.get("price"), 0.0, "line_item price"))
            item_tuples.append(
                (
                    f"{oid}_itm_{idx}",
                    oid,
                    sku,
                    title,
                    qty,
                    round(uprice, 2),
                    round(qty * uprice, 2),
                )
            )

    if mode == "replace":
        db.clear_store_data(include_ad_spend=False, include_sku_costs=False)
    elif seen_ids:
        placeholders = ",".join("?" for _ in seen_ids)
        db.execute(f"DELETE FROM order_items WHERE order_id IN ({placeholders})", seen_ids)
        db.execute(f"DELETE FROM orders WHERE order_id IN ({placeholders})", seen_ids)

    db.bulk_insert(
        "orders",
        [
            "order_id",
            "order_number",
            "customer_id",
            "customer_email",
            "order_date",
            "created_at",
            "channel",
            "is_subscription",
            "gross_revenue",
            "discounts",
            "refunds",
            "shipping_revenue",
            "net_revenue",
            "data_source",
        ],
        order_tuples,
    )
    db.bulk_insert(
        "order_items",
        ["id", "order_id", "sku", "product_name", "quantity", "unit_price", "line_revenue"],
        item_tuples,
    )

    db.set_meta("data_source", "shopify")
    db.set_meta("last_synced_at", datetime.now(timezone.utc).isoformat())

    return {
        "status": "ok",
        "mode": mode,
        "data_source": "shopify",
        "pages_fetched": pages_fetched,
        "orders_imported": len(order_tuples),
        "line_items_imported": len(item_tuples),
        "customers_imported": len(seen_customers),
    }
