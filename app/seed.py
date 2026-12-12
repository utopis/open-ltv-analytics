"""Deterministic synthetic DTC store seeder for Open LTV Analytics.

All records generated here are clearly labeled as demo data (`data_source = 'demo'`).
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import numpy as np

from app.config import DEFAULT_COST_SETTINGS
from app.db import Database

DEMO_SEED = 20261212
SEED_VERSION = "v1.0-solstice-18m"
DEMO_START_DATE = date(2025, 6, 1)
DEMO_END_DATE = date(2026, 11, 30)

DEMO_SKUS: list[dict[str, object]] = [
    {
        "sku": "SOL-HYD-30",
        "product_name": "Daily Electrolytes (30-Pack)",
        "category": "Hydration",
        "unit_price": 42.0,
        "cogs": 9.8,
        "first_weight": 0.28,
    },
    {
        "sku": "SOL-BND-01",
        "product_name": "Morning Ritual Starter Kit",
        "category": "Bundles",
        "unit_price": 96.0,
        "cogs": 24.8,
        "first_weight": 0.19,
    },
    {
        "sku": "SOL-GRN-30",
        "product_name": "Supergreens Daily Blend",
        "category": "Daily Greens",
        "unit_price": 64.0,
        "cogs": 17.5,
        "first_weight": 0.16,
    },
    {
        "sku": "SOL-SLP-30",
        "product_name": "Deep Sleep Magnesium",
        "category": "Sleep",
        "unit_price": 48.0,
        "cogs": 11.2,
        "first_weight": 0.14,
    },
    {
        "sku": "SOL-COL-30",
        "product_name": "Marine Collagen Peptides",
        "category": "Recovery",
        "unit_price": 54.0,
        "cogs": 14.1,
        "first_weight": 0.10,
    },
    {
        "sku": "SOL-HYD-60",
        "product_name": "Daily Electrolytes (60-Pack)",
        "category": "Hydration",
        "unit_price": 74.0,
        "cogs": 16.9,
        "first_weight": 0.06,
    },
    {
        "sku": "SOL-TRV-12",
        "product_name": "Travel Variety Pack (12-Pack)",
        "category": "Hydration",
        "unit_price": 24.0,
        "cogs": 5.9,
        "first_weight": 0.05,
    },
    {
        "sku": "SOL-BOT-01",
        "product_name": "Insulated Shaker Bottle",
        "category": "Accessories",
        "unit_price": 28.0,
        "cogs": 6.4,
        "first_weight": 0.02,
    },
]

# Realistic 1st-order -> 2nd-order product transition probabilities
TRANSITION_MAP: dict[str, list[tuple[str, float]]] = {
    "SOL-HYD-30": [
        ("SOL-HYD-60", 0.36),
        ("SOL-HYD-30", 0.28),
        ("SOL-SLP-30", 0.18),
        ("SOL-GRN-30", 0.10),
        ("SOL-BOT-01", 0.08),
    ],
    "SOL-BND-01": [
        ("SOL-HYD-60", 0.34),
        ("SOL-GRN-30", 0.28),
        ("SOL-SLP-30", 0.22),
        ("SOL-COL-30", 0.16),
    ],
    "SOL-GRN-30": [
        ("SOL-GRN-30", 0.44),
        ("SOL-COL-30", 0.22),
        ("SOL-HYD-60", 0.19),
        ("SOL-SLP-30", 0.15),
    ],
    "SOL-SLP-30": [
        ("SOL-SLP-30", 0.46),
        ("SOL-HYD-30", 0.22),
        ("SOL-GRN-30", 0.18),
        ("SOL-COL-30", 0.14),
    ],
    "SOL-COL-30": [
        ("SOL-COL-30", 0.48),
        ("SOL-GRN-30", 0.26),
        ("SOL-SLP-30", 0.16),
        ("SOL-HYD-30", 0.10),
    ],
    "SOL-HYD-60": [
        ("SOL-HYD-60", 0.56),
        ("SOL-SLP-30", 0.20),
        ("SOL-GRN-30", 0.16),
        ("SOL-COL-30", 0.08),
    ],
    "SOL-TRV-12": [
        ("SOL-HYD-30", 0.48),
        ("SOL-BND-01", 0.24),
        ("SOL-HYD-60", 0.18),
        ("SOL-SLP-30", 0.10),
    ],
    "SOL-BOT-01": [
        ("SOL-HYD-30", 0.45),
        ("SOL-BND-01", 0.30),
        ("SOL-GRN-30", 0.25),
    ],
}

CHANNELS = [
    {"name": "Meta Ads", "weight": 0.43, "sub_rate": 0.33, "repeat_mult": 1.00, "target_cac": 46.0},
    {"name": "Google Ads", "weight": 0.25, "sub_rate": 0.38, "repeat_mult": 1.12, "target_cac": 36.0},
    {"name": "TikTok Ads", "weight": 0.17, "sub_rate": 0.24, "repeat_mult": 0.88, "target_cac": 42.0},
    {"name": "Organic / Direct", "weight": 0.15, "sub_rate": 0.44, "repeat_mult": 1.24, "target_cac": 0.0},
]


def seed_demo_database(db: Database, seed: int = DEMO_SEED) -> dict[str, int | str]:
    """Populate DuckDB with a deterministic 18-month synthetic DTC store dataset."""
    rng = np.random.default_rng(seed)

    db.clear_store_data(include_ad_spend=True, include_sku_costs=True)
    db.update_cost_settings(DEFAULT_COST_SETTINGS)

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    sku_lookup = {str(s["sku"]): s for s in DEMO_SKUS}
    sku_keys = [str(s["sku"]) for s in DEMO_SKUS]
    sku_first_weights = np.array([float(s["first_weight"]) for s in DEMO_SKUS], dtype=float)
    sku_first_weights /= sku_first_weights.sum()

    sku_rows = [
        (
            str(s["sku"]),
            str(s["product_name"]),
            str(s["category"]),
            float(s["unit_price"]),
            float(s["cogs"]),
            now_naive,
        )
        for s in DEMO_SKUS
    ]
    db.bulk_insert(
        "sku_costs",
        ["sku", "product_name", "category", "unit_price", "cogs", "updated_at"],
        sku_rows,
    )

    channel_names = [str(c["name"]) for c in CHANNELS]
    channel_weights = np.array([float(c["weight"]) for c in CHANNELS], dtype=float)
    channel_weights /= channel_weights.sum()
    channel_meta = {str(c["name"]): c for c in CHANNELS}

    total_days = (DEMO_END_DATE - DEMO_START_DATE).days + 1
    order_rows: list[tuple[object, ...]] = []
    item_rows: list[tuple[object, ...]] = []
    spend_rows: list[tuple[object, ...]] = []

    order_seq = 10001
    item_seq = 1
    customer_seq = 1

    # Track daily new customers per paid channel to derive realistic ad spend
    daily_new_by_channel: dict[tuple[date, str], int] = {}

    for day_idx in range(total_days):
        cur_date = DEMO_START_DATE + timedelta(days=day_idx)
        # Gradual brand growth + mild Q4 / summer hydration seasonality + weekend bump
        growth = 1.0 + 0.42 * (day_idx / max(total_days - 1, 1))
        month = cur_date.month
        seasonal = 1.24 if month == 11 else (1.14 if month in (6, 7, 10) else (0.92 if month in (1, 2) else 1.0))
        dow_mult = 1.12 if cur_date.weekday() in (5, 6) else 0.96
        expected_new = 3.6 * growth * seasonal * dow_mult
        n_new = int(rng.poisson(expected_new))

        for _ in range(n_new):
            cust_id = f"cust_{customer_seq:05d}"
            cust_email = f"demo.customer.{customer_seq:05d}@example.com"
            customer_seq += 1

            ch = str(rng.choice(channel_names, p=channel_weights))
            cinfo = channel_meta[ch]
            daily_new_by_channel[(cur_date, ch)] = daily_new_by_channel.get((cur_date, ch), 0) + 1

            is_sub = bool(rng.random() < float(cinfo["sub_rate"]))
            first_sku = str(rng.choice(sku_keys, p=sku_first_weights))
            # Accessories rarely start subscriptions
            if is_sub and first_sku == "SOL-BOT-01":
                first_sku = "SOL-HYD-30"

            # Decide order sequence for this customer up to DEMO_END_DATE
            cur_order_date = cur_date
            cur_sku = first_sku
            order_idx = 0
            max_orders = 12 if is_sub else 7

            while cur_order_date <= DEMO_END_DATE and order_idx < max_orders:
                oid = f"ord_{order_seq}"
                onum = f"#{order_seq}"
                order_seq += 1

                # Build 1-2 line items
                primary = sku_lookup[cur_sku]
                qty_primary = 1 if rng.random() < 0.80 else 2
                lines: list[tuple[str, str, int, float]] = [
                    (cur_sku, str(primary["product_name"]), qty_primary, float(primary["unit_price"]))
                ]

                # Occasional add-on upsell (shaker bottle or travel pack)
                if order_idx == 0 and rng.random() < 0.24 and cur_sku != "SOL-BOT-01":
                    addon_sku = "SOL-BOT-01" if rng.random() < 0.65 else "SOL-TRV-12"
                    addon = sku_lookup[addon_sku]
                    lines.append((addon_sku, str(addon["product_name"]), 1, float(addon["unit_price"])))
                elif order_idx > 0 and rng.random() < 0.18:
                    addon_sku = "SOL-SLP-30" if cur_sku != "SOL-SLP-30" else "SOL-TRV-12"
                    addon = sku_lookup[addon_sku]
                    lines.append((addon_sku, str(addon["product_name"]), 1, float(addon["unit_price"])))

                gross = sum(q * p for _, _, q, p in lines)
                # Subscriber 10% discount; occasional 10-15% promo for one-time buyers
                disc_rate = 0.10 if is_sub else (0.15 if month == 11 and rng.random() < 0.55 else (0.10 if rng.random() < 0.18 else 0.0))
                discounts = round(gross * disc_rate, 2)
                after_disc = max(gross - discounts, 0.0)

                # Free shipping over $65, else $5.95
                shipping_rev = 0.0 if after_disc >= 65.0 else 5.95

                # Refund rate (~3.6% overall, slightly lower on renewals)
                refund_prob = 0.025 if order_idx > 0 else 0.042
                refunds = round(after_disc * (1.0 if rng.random() < 0.65 else 0.45), 2) if rng.random() < refund_prob else 0.0
                net_rev = round(max(after_disc - refunds, 0.0), 2)

                hour = int(rng.integers(7, 23))
                minute = int(rng.integers(0, 60))
                created_ts = datetime(
                    cur_order_date.year,
                    cur_order_date.month,
                    cur_order_date.day,
                    hour,
                    minute,
                    0,
                )

                order_rows.append(
                    (
                        oid,
                        onum,
                        cust_id,
                        cust_email,
                        cur_order_date,
                        created_ts,
                        ch,
                        is_sub,
                        round(gross, 2),
                        discounts,
                        refunds,
                        shipping_rev,
                        net_rev,
                        "demo",
                    )
                )

                for sku_code, prod_name, qty, uprice in lines:
                    item_rows.append(
                        (
                            f"itm_{item_seq:06d}",
                            oid,
                            sku_code,
                            prod_name,
                            qty,
                            uprice,
                            round(qty * uprice, 2),
                        )
                    )
                    item_seq += 1

                # Decide whether customer places a next order and when
                repeat_mult = float(cinfo["repeat_mult"])
                if is_sub:
                    # Subscription retention decays gradually per renewal cycle
                    base_continue = 0.78 if order_idx == 0 else (0.81 if order_idx == 1 else max(0.68, 0.80 - 0.015 * order_idx))
                    continue_prob = min(0.92, base_continue * (0.94 + 0.06 * repeat_mult))
                    if rng.random() >= continue_prob:
                        break
                    gap_days = int(np.clip(round(rng.normal(31.0, 4.5)), 21, 52))
                else:
                    # One-time repeat probability
                    base_repeat = 0.36 if order_idx == 0 else (0.48 if order_idx == 1 else 0.44)
                    continue_prob = min(0.75, base_repeat * repeat_mult)
                    if rng.random() >= continue_prob:
                        break
                    # Realistic lognormal-ish reorder gap (median ~42-55 days)
                    raw_gap = rng.gamma(shape=3.4, scale=14.5 if order_idx == 0 else 13.0)
                    gap_days = int(np.clip(round(raw_gap), 10, 210))

                cur_order_date = cur_order_date + timedelta(days=gap_days)
                if cur_order_date > DEMO_END_DATE:
                    break

                # Pick next primary SKU using transition map
                if is_sub and order_idx >= 1 and rng.random() < 0.72:
                    # Subscribers mostly renew same SKU after initial upgrade
                    next_sku = cur_sku
                else:
                    trans = TRANSITION_MAP.get(cur_sku, [("SOL-HYD-30", 1.0)])
                    t_skus = [t[0] for t in trans]
                    t_probs = np.array([t[1] for t in trans], dtype=float)
                    t_probs /= t_probs.sum()
                    next_sku = str(rng.choice(t_skus, p=t_probs))
                cur_sku = next_sku
                order_idx += 1

    # Generate daily ad spend rows aligned with paid channels & acquisition volume
    spend_seq = 1
    for day_idx in range(total_days):
        cur_date = DEMO_START_DATE + timedelta(days=day_idx)
        q4_cpm = 1.18 if cur_date.month == 11 else (1.06 if cur_date.month == 10 else 1.0)
        for cinfo in CHANNELS:
            ch = str(cinfo["name"])
            target_cac = float(cinfo["target_cac"])
            if target_cac <= 0:
                continue
            acquired = daily_new_by_channel.get((cur_date, ch), 0)
            # Smooth baseline + actual acquisition signal + realistic daily noise
            noise = float(rng.normal(1.0, 0.14))
            base_daily = target_cac * (0.45 + 0.85 * acquired) * q4_cpm * max(0.55, noise)
            spend_amt = round(max(12.0, base_daily), 2)
            spend_rows.append(
                (
                    f"spd_{spend_seq:05d}",
                    cur_date,
                    ch,
                    spend_amt,
                    "Seeded demo spend",
                    "demo",
                )
            )
            spend_seq += 1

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
        order_rows,
    )

    db.bulk_insert(
        "order_items",
        ["id", "order_id", "sku", "product_name", "quantity", "unit_price", "line_revenue"],
        item_rows,
    )

    db.bulk_insert(
        "ad_spend",
        ["id", "spend_date", "channel", "spend", "notes", "data_source"],
        spend_rows,
    )

    db.set_meta("data_source", "demo")
    db.set_meta("seed_version", SEED_VERSION)
    db.set_meta("last_synced_at", datetime.now(timezone.utc).isoformat())

    return {
        "status": "ok",
        "data_source": "demo",
        "seed": seed,
        "orders": len(order_rows),
        "order_items": len(item_rows),
        "customers": customer_seq - 1,
        "ad_spend_rows": len(spend_rows),
    }


def main() -> None:
    db = Database.get_instance()
    summary = seed_demo_database(db)
    print(
        f"Seeded demo store ({SEED_VERSION}): "
        f"{summary['customers']} customers, {summary['orders']} orders, "
        f"{summary['ad_spend_rows']} ad spend rows."
    )


if __name__ == "__main__":
    main()
