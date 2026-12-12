"""DuckDB analytical queries for cohorts, CAC payback, repurchase, journeys, subscriptions, and P&L."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np

from app.db import Database

COHORT_HORIZONS = [0, 30, 60, 90, 180, 365]
PAYBACK_DAYS = [0, 15, 30, 45, 60, 90, 120, 150, 180, 270, 365]
TBO_BUCKETS: list[tuple[str, int, int | None]] = [
    ("0–14d", 0, 14),
    ("15–30d", 15, 30),
    ("31–45d", 31, 45),
    ("46–60d", 46, 60),
    ("61–90d", 61, 90),
    ("91–120d", 91, 120),
    ("121–180d", 121, 180),
    ("180+d", 181, None),
]


def _order_financials_cte(settings: dict[str, float]) -> str:
    """SQL CTE computing order-level COGS, variable costs, and gross profit dynamically."""
    ship = float(settings["shipping_cost_per_order"])
    fee_pct = float(settings["payment_fee_pct"])
    fee_fixed = float(settings["payment_fee_fixed"])
    handling = float(settings["handling_cost_per_order"])
    default_cogs_pct = float(settings["default_cogs_pct"])

    return f"""
        item_cogs AS (
            SELECT
                oi.order_id,
                SUM(oi.quantity * COALESCE(sc.cogs, oi.unit_price * {default_cogs_pct})) AS calc_cogs
            FROM order_items oi
            LEFT JOIN sku_costs sc ON oi.sku = sc.sku
            GROUP BY oi.order_id
        ),
        order_fin AS (
            SELECT
                o.order_id,
                o.order_number,
                o.customer_id,
                o.order_date,
                o.created_at,
                o.channel,
                o.is_subscription,
                o.gross_revenue,
                o.discounts,
                o.refunds,
                o.shipping_revenue,
                o.net_revenue,
                COALESCE(ic.calc_cogs, o.net_revenue * {default_cogs_pct}) AS cogs,
                {ship} AS shipping_cost,
                GREATEST(o.net_revenue + o.shipping_revenue, 0.0) * {fee_pct} + {fee_fixed} AS payment_fees,
                {handling} AS handling_cost,
                (o.net_revenue + o.shipping_revenue)
                    - COALESCE(ic.calc_cogs, o.net_revenue * {default_cogs_pct})
                    - {ship}
                    - (GREATEST(o.net_revenue + o.shipping_revenue, 0.0) * {fee_pct} + {fee_fixed})
                    - {handling} AS gross_profit
            FROM orders o
            LEFT JOIN item_cogs ic ON o.order_id = ic.order_id
        ),
        customer_first AS (
            SELECT
                customer_id,
                MIN(order_date) AS first_order_date,
                strftime(MIN(order_date), '%Y-%m') AS cohort_month,
                ARG_MIN(channel, created_at) AS acq_channel,
                ARG_MIN(is_subscription, created_at) AS acq_is_subscription,
                COUNT(*) AS customer_orders,
                MAX(order_date) AS last_order_date
            FROM orders
            GROUP BY customer_id
        )
    """


def get_store_summary(db: Database) -> dict[str, Any]:
    row = db.fetchone_dict(
        """
        SELECT
            COUNT(*) AS order_count,
            COUNT(DISTINCT customer_id) AS customer_count,
            CAST(MIN(order_date) AS VARCHAR) AS min_date,
            CAST(MAX(order_date) AS VARCHAR) AS max_date
        FROM orders
        """
    )
    channels = [
        str(r["channel"])
        for r in db.fetchall_dicts("SELECT DISTINCT channel FROM orders ORDER BY channel")
    ]
    spend_channels = [
        str(r["channel"])
        for r in db.fetchall_dicts("SELECT DISTINCT channel FROM ad_spend ORDER BY channel")
    ]
    all_channels = sorted(set(channels) | set(spend_channels))
    return {
        "order_count": int(row["order_count"]) if row and row["order_count"] else 0,
        "customer_count": int(row["customer_count"]) if row and row["customer_count"] else 0,
        "min_date": row["min_date"] if row else None,
        "max_date": row["max_date"] if row else None,
        "channels": all_channels,
        "data_source": db.get_meta("data_source", "demo"),
        "last_synced_at": db.get_meta("last_synced_at", ""),
    }


def get_cohorts(
    db: Database,
    metric: str = "revenue_ltv",
    channel: str | None = None,
    order_type: str = "all",
) -> dict[str, Any]:
    settings = db.get_cost_settings()
    cte = _order_financials_cte(settings)

    max_row = db.fetchone_dict("SELECT MAX(order_date) AS max_date FROM orders")
    if not max_row or max_row["max_date"] is None:
        return {
            "metric": metric,
            "channel": channel or "all",
            "order_type": order_type,
            "horizons": COHORT_HORIZONS,
            "cohorts": [],
            "summary": None,
            "channels": [],
            "max_date": None,
        }

    filters = ["1=1"]
    params: list[Any] = []
    if channel and channel != "all":
        filters.append("cf.acq_channel = ?")
        params.append(channel)
    if order_type == "subscription":
        filters.append("cf.acq_is_subscription = TRUE")
    elif order_type == "one_time":
        filters.append("cf.acq_is_subscription = FALSE")
    where_clause = " AND ".join(filters)

    sql = f"""
        WITH {cte},
        max_dt AS (SELECT MAX(order_date) AS ref_date FROM orders),
        filtered_cust AS (
            SELECT
                cf.customer_id,
                cf.cohort_month,
                cf.first_order_date,
                DATEDIFF('day', cf.first_order_date, cf.last_order_date) AS active_span_days,
                DATEDIFF('day', cf.first_order_date, m.ref_date) AS age_days
            FROM customer_first cf
            CROSS JOIN max_dt m
            WHERE {where_clause}
        ),
        cust_horizon AS (
            SELECT
                fc.customer_id,
                fc.cohort_month,
                fc.age_days,
                fc.active_span_days,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 0 THEN ofin.net_revenue ELSE 0 END) AS rev_0,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 30 THEN ofin.net_revenue ELSE 0 END) AS rev_30,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 60 THEN ofin.net_revenue ELSE 0 END) AS rev_60,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 90 THEN ofin.net_revenue ELSE 0 END) AS rev_90,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 180 THEN ofin.net_revenue ELSE 0 END) AS rev_180,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 365 THEN ofin.net_revenue ELSE 0 END) AS rev_365,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 0 THEN ofin.gross_profit ELSE 0 END) AS mar_0,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 30 THEN ofin.gross_profit ELSE 0 END) AS mar_30,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 60 THEN ofin.gross_profit ELSE 0 END) AS mar_60,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 90 THEN ofin.gross_profit ELSE 0 END) AS mar_90,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 180 THEN ofin.gross_profit ELSE 0 END) AS mar_180,
                SUM(CASE WHEN DATEDIFF('day', fc.first_order_date, ofin.order_date) <= 365 THEN ofin.gross_profit ELSE 0 END) AS mar_365
            FROM filtered_cust fc
            JOIN order_fin ofin ON ofin.customer_id = fc.customer_id
            GROUP BY fc.customer_id, fc.cohort_month, fc.age_days, fc.active_span_days
        )
        SELECT
            cohort_month,
            COUNT(*) AS customers,
            COUNT(*) FILTER (WHERE age_days >= 30) AS m_30,
            COUNT(*) FILTER (WHERE age_days >= 60) AS m_60,
            COUNT(*) FILTER (WHERE age_days >= 90) AS m_90,
            COUNT(*) FILTER (WHERE age_days >= 180) AS m_180,
            COUNT(*) FILTER (WHERE age_days >= 365) AS m_365,
            AVG(rev_0) AS rev_ltv_0,
            AVG(rev_30) FILTER (WHERE age_days >= 30) AS rev_ltv_30,
            AVG(rev_60) FILTER (WHERE age_days >= 60) AS rev_ltv_60,
            AVG(rev_90) FILTER (WHERE age_days >= 90) AS rev_ltv_90,
            AVG(rev_180) FILTER (WHERE age_days >= 180) AS rev_ltv_180,
            AVG(rev_365) FILTER (WHERE age_days >= 365) AS rev_ltv_365,
            AVG(mar_0) AS mar_ltv_0,
            AVG(mar_30) FILTER (WHERE age_days >= 30) AS mar_ltv_30,
            AVG(mar_60) FILTER (WHERE age_days >= 60) AS mar_ltv_60,
            AVG(mar_90) FILTER (WHERE age_days >= 90) AS mar_ltv_90,
            AVG(mar_180) FILTER (WHERE age_days >= 180) AS mar_ltv_180,
            AVG(mar_365) FILTER (WHERE age_days >= 365) AS mar_ltv_365,
            100.0 AS ret_0,
            100.0 * AVG(CASE WHEN active_span_days >= 30 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 30) AS ret_30,
            100.0 * AVG(CASE WHEN active_span_days >= 60 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 60) AS ret_60,
            100.0 * AVG(CASE WHEN active_span_days >= 90 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 90) AS ret_90,
            100.0 * AVG(CASE WHEN active_span_days >= 180 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 180) AS ret_180,
            100.0 * AVG(CASE WHEN active_span_days >= 365 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 365) AS ret_365
        FROM cust_horizon
        GROUP BY cohort_month
        ORDER BY cohort_month ASC
    """

    raw_rows = db.fetchall_dicts(sql, params)

    def _r(val: Any, digits: int = 2) -> float | None:
        if val is None:
            return None
        return round(float(val), digits)

    cohorts: list[dict[str, Any]] = []
    for r in raw_rows:
        cohorts.append(
            {
                "cohort_month": str(r["cohort_month"]),
                "customers": int(r["customers"]),
                "mature_counts": {
                    "0": int(r["customers"]),
                    "30": int(r["m_30"] or 0),
                    "60": int(r["m_60"] or 0),
                    "90": int(r["m_90"] or 0),
                    "180": int(r["m_180"] or 0),
                    "365": int(r["m_365"] or 0),
                },
                "revenue_ltv": {
                    "0": _r(r["rev_ltv_0"]),
                    "30": _r(r["rev_ltv_30"]),
                    "60": _r(r["rev_ltv_60"]),
                    "90": _r(r["rev_ltv_90"]),
                    "180": _r(r["rev_ltv_180"]),
                    "365": _r(r["rev_ltv_365"]),
                },
                "margin_ltv": {
                    "0": _r(r["mar_ltv_0"]),
                    "30": _r(r["mar_ltv_30"]),
                    "60": _r(r["mar_ltv_60"]),
                    "90": _r(r["mar_ltv_90"]),
                    "180": _r(r["mar_ltv_180"]),
                    "365": _r(r["mar_ltv_365"]),
                },
                "retention_pct": {
                    "0": 100.0,
                    "30": _r(r["ret_30"], 1),
                    "60": _r(r["ret_60"], 1),
                    "90": _r(r["ret_90"], 1),
                    "180": _r(r["ret_180"], 1),
                    "365": _r(r["ret_365"], 1),
                },
            }
        )

    # Weighted summary across mature cohorts
    summary: dict[str, Any] | None = None
    if cohorts:
        total_cust = sum(c["customers"] for c in cohorts)
        summary_rev: dict[str, float | None] = {}
        summary_mar: dict[str, float | None] = {}
        summary_ret: dict[str, float | None] = {}
        for h in COHORT_HORIZONS:
            hk = str(h)
            w_rev = sum(c["revenue_ltv"][hk] * c["mature_counts"][hk] for c in cohorts if c["revenue_ltv"][hk] is not None and c["mature_counts"][hk] > 0)
            w_mar = sum(c["margin_ltv"][hk] * c["mature_counts"][hk] for c in cohorts if c["margin_ltv"][hk] is not None and c["mature_counts"][hk] > 0)
            w_ret = sum(c["retention_pct"][hk] * c["mature_counts"][hk] for c in cohorts if c["retention_pct"][hk] is not None and c["mature_counts"][hk] > 0)
            denom = sum(c["mature_counts"][hk] for c in cohorts if c["revenue_ltv"][hk] is not None and c["mature_counts"][hk] > 0)
            summary_rev[hk] = round(w_rev / denom, 2) if denom > 0 else None
            summary_mar[hk] = round(w_mar / denom, 2) if denom > 0 else None
            summary_ret[hk] = round(w_ret / denom, 1) if denom > 0 else None
        summary = {
            "cohort_month": "All Mature Cohorts",
            "customers": total_cust,
            "revenue_ltv": summary_rev,
            "margin_ltv": summary_mar,
            "retention_pct": summary_ret,
        }

    channels = [
        str(r["channel"])
        for r in db.fetchall_dicts("SELECT DISTINCT channel FROM orders ORDER BY channel")
    ]
    return {
        "metric": metric,
        "channel": channel or "all",
        "order_type": order_type,
        "horizons": COHORT_HORIZONS,
        "cohorts": cohorts,
        "summary": summary,
        "channels": channels,
        "max_date": str(max_row["max_date"]),
    }


def _interpolate_breakeven(cac: float, points: list[dict[str, Any]]) -> float | None:
    if cac <= 0.0:
        return 0.0
    valid = [p for p in points if p["margin_ltv"] is not None]
    if not valid:
        return None
    if valid[0]["margin_ltv"] >= cac:
        return float(valid[0]["day"])
    for prev, curr in zip(valid, valid[1:]):
        if curr["margin_ltv"] >= cac:
            m0 = float(prev["margin_ltv"])
            m1 = float(curr["margin_ltv"])
            d0 = float(prev["day"])
            d1 = float(curr["day"])
            if m1 <= m0:
                return round(d1, 1)
            frac = (cac - m0) / (m1 - m0)
            return round(d0 + frac * (d1 - d0), 1)
    return None


def get_payback(db: Database, group_by: str = "channel") -> dict[str, Any]:
    settings = db.get_cost_settings()
    cte = _order_financials_cte(settings)

    max_row = db.fetchone_dict("SELECT MAX(order_date) AS max_date FROM orders")
    if not max_row or max_row["max_date"] is None:
        return {
            "group_by": group_by,
            "days": PAYBACK_DAYS,
            "groups": [],
            "blended": None,
        }

    group_expr = "cf.acq_channel" if group_by == "channel" else "cf.cohort_month"
    spend_group_expr = "channel" if group_by == "channel" else "strftime(spend_date, '%Y-%m')"

    # Build dynamic horizon expressions for PAYBACK_DAYS
    rev_selects = ",\n".join(
        f"SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= {d} THEN ofin.net_revenue ELSE 0 END) AS rev_{d}"
        for d in PAYBACK_DAYS
    )
    mar_selects = ",\n".join(
        f"SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= {d} THEN ofin.gross_profit ELSE 0 END) AS mar_{d}"
        for d in PAYBACK_DAYS
    )
    agg_selects = ",\n".join(
        f"""
        AVG(rev_{d}) FILTER (WHERE age_days >= {d}) AS avg_rev_{d},
        AVG(mar_{d}) FILTER (WHERE age_days >= {d}) AS avg_mar_{d},
        COUNT(*) FILTER (WHERE age_days >= {d}) AS cnt_{d}
        """
        for d in PAYBACK_DAYS
    )

    sql = f"""
        WITH {cte},
        max_dt AS (SELECT MAX(order_date) AS ref_date FROM orders),
        cust_curve AS (
            SELECT
                {group_expr} AS grp,
                cf.customer_id,
                DATEDIFF('day', cf.first_order_date, m.ref_date) AS age_days,
                {rev_selects},
                {mar_selects}
            FROM customer_first cf
            CROSS JOIN max_dt m
            JOIN order_fin ofin ON ofin.customer_id = cf.customer_id
            GROUP BY {group_expr}, cf.customer_id, cf.first_order_date, m.ref_date
        ),
        spend_agg AS (
            SELECT {spend_group_expr} AS grp, SUM(spend) AS total_spend
            FROM ad_spend
            GROUP BY {spend_group_expr}
        )
        SELECT
            cc.grp AS group_key,
            COUNT(*) AS customers,
            COALESCE(sa.total_spend, 0.0) AS total_ad_spend,
            {agg_selects}
        FROM cust_curve cc
        LEFT JOIN spend_agg sa ON sa.grp = cc.grp
        GROUP BY cc.grp, sa.total_spend
        ORDER BY {'COUNT(*) DESC' if group_by == 'channel' else 'cc.grp ASC'}
    """

    rows = db.fetchall_dicts(sql)
    groups: list[dict[str, Any]] = []

    for r in rows:
        customers = int(r["customers"])
        spend = round(float(r["total_ad_spend"] or 0.0), 2)
        cac = round(spend / customers, 2) if customers > 0 else 0.0

        curve: list[dict[str, Any]] = []
        for d in PAYBACK_DAYS:
            cnt = int(r[f"cnt_{d}"] or 0)
            rev_v = round(float(r[f"avg_rev_{d}"]), 2) if (cnt > 0 and r[f"avg_rev_{d}"] is not None) else None
            mar_v = round(float(r[f"avg_mar_{d}"]), 2) if (cnt > 0 and r[f"avg_mar_{d}"] is not None) else None
            net_vs_cac = round(mar_v - cac, 2) if mar_v is not None else None
            curve.append(
                {
                    "day": d,
                    "mature_customers": cnt,
                    "revenue_ltv": rev_v,
                    "margin_ltv": mar_v,
                    "net_profit_vs_cac": net_vs_cac,
                }
            )

        breakeven = _interpolate_breakeven(cac, curve)
        m90 = next((p["margin_ltv"] for p in curve if p["day"] == 90), None)
        m180 = next((p["margin_ltv"] for p in curve if p["day"] == 180), None)
        m365 = next((p["margin_ltv"] for p in curve if p["day"] == 365), None)
        r90 = next((p["revenue_ltv"] for p in curve if p["day"] == 90), None)

        groups.append(
            {
                "group": str(r["group_key"]),
                "customers": customers,
                "total_ad_spend": spend,
                "cac": cac,
                "breakeven_day": breakeven,
                "revenue_ltv_90d": r90,
                "margin_ltv_90d": m90,
                "margin_ltv_180d": m180,
                "margin_ltv_365d": m365,
                "ltv_cac_90d": round(m90 / cac, 2) if (cac > 0 and m90 is not None) else None,
                "ltv_cac_180d": round(m180 / cac, 2) if (cac > 0 and m180 is not None) else None,
                "ltv_cac_365d": round(m365 / cac, 2) if (cac > 0 and m365 is not None) else None,
                "curve": curve,
            }
        )

    # Blended summary across all customers and all ad spend
    total_customers = sum(g["customers"] for g in groups)
    total_spend_row = db.fetchone_dict("SELECT COALESCE(SUM(spend), 0.0) AS s FROM ad_spend")
    total_spend = round(float(total_spend_row["s"]), 2) if total_spend_row else 0.0
    blended_cac = round(total_spend / total_customers, 2) if total_customers > 0 else 0.0

    blended_curve: list[dict[str, Any]] = []
    for idx, d in enumerate(PAYBACK_DAYS):
        w_rev = sum(g["curve"][idx]["revenue_ltv"] * g["curve"][idx]["mature_customers"] for g in groups if g["curve"][idx]["revenue_ltv"] is not None)
        w_mar = sum(g["curve"][idx]["margin_ltv"] * g["curve"][idx]["mature_customers"] for g in groups if g["curve"][idx]["margin_ltv"] is not None)
        denom = sum(g["curve"][idx]["mature_customers"] for g in groups if g["curve"][idx]["margin_ltv"] is not None)
        rev_v = round(w_rev / denom, 2) if denom > 0 else None
        mar_v = round(w_mar / denom, 2) if denom > 0 else None
        blended_curve.append(
            {
                "day": d,
                "mature_customers": denom,
                "revenue_ltv": rev_v,
                "margin_ltv": mar_v,
                "net_profit_vs_cac": round(mar_v - blended_cac, 2) if mar_v is not None else None,
            }
        )

    blended_be = _interpolate_breakeven(blended_cac, blended_curve)
    bm90 = next((p["margin_ltv"] for p in blended_curve if p["day"] == 90), None)
    bm180 = next((p["margin_ltv"] for p in blended_curve if p["day"] == 180), None)
    bm365 = next((p["margin_ltv"] for p in blended_curve if p["day"] == 365), None)
    blended = {
        "group": "Blended Store",
        "customers": total_customers,
        "total_ad_spend": total_spend,
        "cac": blended_cac,
        "breakeven_day": blended_be,
        "margin_ltv_90d": bm90,
        "margin_ltv_180d": bm180,
        "margin_ltv_365d": bm365,
        "ltv_cac_90d": round(bm90 / blended_cac, 2) if (blended_cac > 0 and bm90 is not None) else None,
        "ltv_cac_180d": round(bm180 / blended_cac, 2) if (blended_cac > 0 and bm180 is not None) else None,
        "ltv_cac_365d": round(bm365 / blended_cac, 2) if (blended_cac > 0 and bm365 is not None) else None,
        "curve": blended_curve,
    }

    return {
        "group_by": group_by,
        "days": PAYBACK_DAYS,
        "groups": groups,
        "blended": blended,
    }


def get_repurchase(db: Database) -> dict[str, Any]:
    rows = db.fetchall_dicts(
        """
        WITH ranked AS (
            SELECT
                customer_id,
                order_date,
                ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY created_at ASC, order_id ASC) AS ord_num,
                LAG(order_date) OVER (PARTITION BY customer_id ORDER BY created_at ASC, order_id ASC) AS prev_date
            FROM orders
        )
        SELECT
            ord_num,
            DATEDIFF('day', prev_date, order_date) AS days_between
        FROM ranked
        """
    )

    if not rows:
        return {
            "summary": {
                "total_customers": 0,
                "repeat_customers": 0,
                "repeat_rate_pct": 0.0,
                "second_to_third_rate_pct": 0.0,
                "third_to_fourth_rate_pct": 0.0,
                "avg_orders_per_customer": 0.0,
                "median_days_1_to_2": None,
                "mean_days_1_to_2": None,
                "p75_days_1_to_2": None,
                "median_days_2_to_3": None,
                "mean_days_2_to_3": None,
                "p75_days_2_to_3": None,
            },
            "histogram": [],
        }

    c1 = sum(1 for r in rows if int(r["ord_num"]) == 1)
    c2 = sum(1 for r in rows if int(r["ord_num"]) == 2)
    c3 = sum(1 for r in rows if int(r["ord_num"]) == 3)
    c4 = sum(1 for r in rows if int(r["ord_num"]) == 4)

    gaps_12 = [max(0, int(r["days_between"])) for r in rows if int(r["ord_num"]) == 2 and r["days_between"] is not None]
    gaps_23 = [max(0, int(r["days_between"])) for r in rows if int(r["ord_num"]) == 3 and r["days_between"] is not None]

    def _stats(vals: list[int]) -> tuple[float | None, float | None, float | None]:
        if not vals:
            return None, None, None
        arr = np.array(vals, dtype=float)
        return (
            round(float(np.median(arr)), 1),
            round(float(np.mean(arr)), 1),
            round(float(np.percentile(arr, 75)), 1),
        )

    med12, mean12, p75_12 = _stats(gaps_12)
    med23, mean23, p75_23 = _stats(gaps_23)

    histogram: list[dict[str, Any]] = []
    n12 = len(gaps_12)
    n23 = len(gaps_23)
    for label, lo, hi in TBO_BUCKETS:
        cnt12 = sum(1 for g in gaps_12 if g >= lo and (hi is None or g <= hi))
        cnt23 = sum(1 for g in gaps_23 if g >= lo and (hi is None or g <= hi))
        histogram.append(
            {
                "bucket": label,
                "min_days": lo,
                "max_days": hi,
                "first_to_second_count": cnt12,
                "first_to_second_pct": round((cnt12 / n12) * 100.0, 1) if n12 > 0 else 0.0,
                "second_to_third_count": cnt23,
                "second_to_third_pct": round((cnt23 / n23) * 100.0, 1) if n23 > 0 else 0.0,
            }
        )

    return {
        "summary": {
            "total_customers": c1,
            "repeat_customers": c2,
            "repeat_rate_pct": round((c2 / c1) * 100.0, 1) if c1 > 0 else 0.0,
            "second_to_third_rate_pct": round((c3 / c2) * 100.0, 1) if c2 > 0 else 0.0,
            "third_to_fourth_rate_pct": round((c4 / c3) * 100.0, 1) if c3 > 0 else 0.0,
            "avg_orders_per_customer": round(len(rows) / c1, 2) if c1 > 0 else 0.0,
            "median_days_1_to_2": med12,
            "mean_days_1_to_2": mean12,
            "p75_days_1_to_2": p75_12,
            "median_days_2_to_3": med23,
            "mean_days_2_to_3": mean23,
            "p75_days_2_to_3": p75_23,
        },
        "histogram": histogram,
    }


def get_product_journey(db: Database, min_customers: int = 1) -> dict[str, Any]:
    rows = db.fetchall_dicts(
        """
        WITH ranked_orders AS (
            SELECT
                order_id,
                customer_id,
                order_date,
                net_revenue,
                ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY created_at ASC, order_id ASC) AS ord_num
            FROM orders
        ),
        primary_item AS (
            SELECT
                order_id,
                ARG_MAX(sku, line_revenue) AS primary_sku,
                ARG_MAX(product_name, line_revenue) AS primary_product
            FROM order_items
            GROUP BY order_id
        ),
        pairs AS (
            SELECT
                o1.customer_id,
                p1.primary_sku AS first_sku,
                p1.primary_product AS first_product,
                p2.primary_sku AS second_sku,
                p2.primary_product AS second_product,
                DATEDIFF('day', o1.order_date, o2.order_date) AS days_between,
                o2.net_revenue AS second_order_rev
            FROM ranked_orders o1
            JOIN ranked_orders o2 ON o1.customer_id = o2.customer_id AND o1.ord_num = 1 AND o2.ord_num = 2
            JOIN primary_item p1 ON p1.order_id = o1.order_id
            JOIN primary_item p2 ON p2.order_id = o2.order_id
        ),
        source_totals AS (
            SELECT first_sku, COUNT(*) AS src_total
            FROM pairs
            GROUP BY first_sku
        )
        SELECT
            p.first_sku,
            p.first_product,
            p.second_sku,
            p.second_product,
            COUNT(*) AS customers,
            ROUND(100.0 * COUNT(*) / st.src_total, 1) AS transition_pct,
            ROUND(AVG(p.days_between), 1) AS avg_days_between,
            ROUND(AVG(p.second_order_rev), 2) AS avg_second_order_rev
        FROM pairs p
        JOIN source_totals st ON st.first_sku = p.first_sku
        GROUP BY p.first_sku, p.first_product, p.second_sku, p.second_product, st.src_total
        HAVING COUNT(*) >= ?
        ORDER BY customers DESC, first_sku ASC, second_sku ASC
        """,
        [max(1, int(min_customers))],
    )

    transitions: list[dict[str, Any]] = [
        {
            "first_sku": str(r["first_sku"]),
            "first_product": str(r["first_product"]),
            "second_sku": str(r["second_sku"]),
            "second_product": str(r["second_product"]),
            "customers": int(r["customers"]),
            "transition_pct": float(r["transition_pct"]),
            "avg_days_between": float(r["avg_days_between"]),
            "avg_second_order_rev": float(r["avg_second_order_rev"]),
        }
        for r in rows
    ]

    # Build top-18 Sankey links so the diagram stays crisp and readable
    top_links = transitions[:18]
    left_names = list(dict.fromkeys(f"1st: {t['first_product']}" for t in top_links))
    right_names = list(dict.fromkeys(f"2nd: {t['second_product']}" for t in top_links))
    nodes = [{"name": n, "side": "source"} for n in left_names] + [{"name": n, "side": "target"} for n in right_names]
    node_index = {n["name"]: idx for idx, n in enumerate(nodes)}

    links = [
        {
            "source": node_index[f"1st: {t['first_product']}"],
            "target": node_index[f"2nd: {t['second_product']}"],
            "source_label": t["first_product"],
            "target_label": t["second_product"],
            "value": t["customers"],
            "transition_pct": t["transition_pct"],
            "avg_days_between": t["avg_days_between"],
        }
        for t in top_links
    ]

    total_repeat_journeys = sum(t["customers"] for t in transitions)
    same_sku_journeys = sum(t["customers"] for t in transitions if t["first_sku"] == t["second_sku"])
    cross_sell_pct = round(100.0 * (total_repeat_journeys - same_sku_journeys) / total_repeat_journeys, 1) if total_repeat_journeys > 0 else 0.0

    return {
        "summary": {
            "total_repeat_journeys": total_repeat_journeys,
            "unique_paths": len(transitions),
            "same_sku_reorder_pct": round(100.0 * same_sku_journeys / total_repeat_journeys, 1) if total_repeat_journeys > 0 else 0.0,
            "cross_sell_pct": cross_sell_pct,
            "top_path": transitions[0] if transitions else None,
        },
        "sankey": {
            "nodes": nodes,
            "links": links,
        },
        "transitions": transitions,
    }


def get_subscriptions_comparison(db: Database) -> dict[str, Any]:
    settings = db.get_cost_settings()
    cte = _order_financials_cte(settings)

    max_row = db.fetchone_dict("SELECT MAX(order_date) AS max_date FROM orders")
    if not max_row or max_row["max_date"] is None:
        return {
            "segments": [],
            "curve": [],
            "monthly_cohorts": [],
        }

    sql = f"""
        WITH {cte},
        max_dt AS (SELECT MAX(order_date) AS ref_date FROM orders),
        cust_agg AS (
            SELECT
                cf.customer_id,
                CASE WHEN cf.acq_is_subscription THEN 'subscription' ELSE 'one_time' END AS segment,
                cf.cohort_month,
                cf.customer_orders,
                DATEDIFF('day', cf.first_order_date, cf.last_order_date) AS active_span_days,
                DATEDIFF('day', cf.first_order_date, m.ref_date) AS age_days,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 0 THEN ofin.net_revenue ELSE 0 END) AS rev_0,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 30 THEN ofin.net_revenue ELSE 0 END) AS rev_30,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 60 THEN ofin.net_revenue ELSE 0 END) AS rev_60,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 90 THEN ofin.net_revenue ELSE 0 END) AS rev_90,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 180 THEN ofin.net_revenue ELSE 0 END) AS rev_180,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 365 THEN ofin.net_revenue ELSE 0 END) AS rev_365,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 0 THEN ofin.gross_profit ELSE 0 END) AS mar_0,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 30 THEN ofin.gross_profit ELSE 0 END) AS mar_30,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 60 THEN ofin.gross_profit ELSE 0 END) AS mar_60,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 90 THEN ofin.gross_profit ELSE 0 END) AS mar_90,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 180 THEN ofin.gross_profit ELSE 0 END) AS mar_180,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 365 THEN ofin.gross_profit ELSE 0 END) AS mar_365
            FROM customer_first cf
            CROSS JOIN max_dt m
            JOIN order_fin ofin ON ofin.customer_id = cf.customer_id
            GROUP BY cf.customer_id, cf.acq_is_subscription, cf.cohort_month, cf.customer_orders, cf.first_order_date, cf.last_order_date, m.ref_date
        )
        SELECT
            segment,
            COUNT(*) AS customers,
            AVG(customer_orders) AS avg_orders,
            100.0 * AVG(CASE WHEN customer_orders >= 2 THEN 1.0 ELSE 0.0 END) AS repeat_rate_pct,
            AVG(rev_0) AS rev_0,
            AVG(rev_30) FILTER (WHERE age_days >= 30) AS rev_30,
            AVG(rev_60) FILTER (WHERE age_days >= 60) AS rev_60,
            AVG(rev_90) FILTER (WHERE age_days >= 90) AS rev_90,
            AVG(rev_180) FILTER (WHERE age_days >= 180) AS rev_180,
            AVG(rev_365) FILTER (WHERE age_days >= 365) AS rev_365,
            AVG(mar_0) AS mar_0,
            AVG(mar_30) FILTER (WHERE age_days >= 30) AS mar_30,
            AVG(mar_60) FILTER (WHERE age_days >= 60) AS mar_60,
            AVG(mar_90) FILTER (WHERE age_days >= 90) AS mar_90,
            AVG(mar_180) FILTER (WHERE age_days >= 180) AS mar_180,
            AVG(mar_365) FILTER (WHERE age_days >= 365) AS mar_365,
            100.0 * AVG(CASE WHEN active_span_days >= 30 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 30) AS ret_30,
            100.0 * AVG(CASE WHEN active_span_days >= 90 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 90) AS ret_90,
            100.0 * AVG(CASE WHEN active_span_days >= 180 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 180) AS ret_180,
            100.0 * AVG(CASE WHEN active_span_days >= 365 THEN 1.0 ELSE 0.0 END) FILTER (WHERE age_days >= 365) AS ret_365
        FROM cust_agg
        GROUP BY segment
        ORDER BY segment DESC
    """
    seg_rows = db.fetchall_dicts(sql)
    total_cust = sum(int(r["customers"]) for r in seg_rows)

    def _r(val: Any, d: int = 2) -> float | None:
        return round(float(val), d) if val is not None else None

    seg_map: dict[str, dict[str, Any]] = {}
    segments: list[dict[str, Any]] = []
    for r in seg_rows:
        seg_key = str(r["segment"])
        rec = {
            "segment": seg_key,
            "label": "Subscription Cohort" if seg_key == "subscription" else "One-Time Cohort",
            "customers": int(r["customers"]),
            "customer_share_pct": round(100.0 * int(r["customers"]) / total_cust, 1) if total_cust > 0 else 0.0,
            "first_order_aov": _r(r["rev_0"]),
            "avg_orders_per_customer": _r(r["avg_orders"], 2),
            "repeat_rate_pct": _r(r["repeat_rate_pct"], 1),
            "revenue_ltv": {
                "0": _r(r["rev_0"]),
                "30": _r(r["rev_30"]),
                "60": _r(r["rev_60"]),
                "90": _r(r["rev_90"]),
                "180": _r(r["rev_180"]),
                "365": _r(r["rev_365"]),
            },
            "margin_ltv": {
                "0": _r(r["mar_0"]),
                "30": _r(r["mar_30"]),
                "60": _r(r["mar_60"]),
                "90": _r(r["mar_90"]),
                "180": _r(r["mar_180"]),
                "365": _r(r["mar_365"]),
            },
            "retention_pct": {
                "30": _r(r["ret_30"], 1),
                "90": _r(r["ret_90"], 1),
                "180": _r(r["ret_180"], 1),
                "365": _r(r["ret_365"], 1),
            },
        }
        segments.append(rec)
        seg_map[seg_key] = rec

    curve = []
    for h in COHORT_HORIZONS:
        hk = str(h)
        curve.append(
            {
                "day": h,
                "subscription_rev_ltv": seg_map.get("subscription", {}).get("revenue_ltv", {}).get(hk),
                "one_time_rev_ltv": seg_map.get("one_time", {}).get("revenue_ltv", {}).get(hk),
                "subscription_margin_ltv": seg_map.get("subscription", {}).get("margin_ltv", {}).get(hk),
                "one_time_margin_ltv": seg_map.get("one_time", {}).get("margin_ltv", {}).get(hk),
            }
        )

    monthly_sql = f"""
        WITH {cte},
        max_dt AS (SELECT MAX(order_date) AS ref_date FROM orders),
        cust_90 AS (
            SELECT
                cf.cohort_month,
                cf.acq_is_subscription,
                DATEDIFF('day', cf.first_order_date, m.ref_date) AS age_days,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 90 THEN ofin.net_revenue ELSE 0 END) AS rev_90,
                SUM(CASE WHEN DATEDIFF('day', cf.first_order_date, ofin.order_date) <= 90 THEN ofin.gross_profit ELSE 0 END) AS mar_90
            FROM customer_first cf
            CROSS JOIN max_dt m
            JOIN order_fin ofin ON ofin.customer_id = cf.customer_id
            GROUP BY cf.customer_id, cf.cohort_month, cf.acq_is_subscription, cf.first_order_date, m.ref_date
        )
        SELECT
            cohort_month,
            COUNT(*) FILTER (WHERE acq_is_subscription) AS sub_customers,
            COUNT(*) FILTER (WHERE NOT acq_is_subscription) AS onetime_customers,
            AVG(rev_90) FILTER (WHERE acq_is_subscription AND age_days >= 90) AS sub_rev_ltv_90d,
            AVG(rev_90) FILTER (WHERE NOT acq_is_subscription AND age_days >= 90) AS onetime_rev_ltv_90d,
            AVG(mar_90) FILTER (WHERE acq_is_subscription AND age_days >= 90) AS sub_margin_ltv_90d,
            AVG(mar_90) FILTER (WHERE NOT acq_is_subscription AND age_days >= 90) AS onetime_margin_ltv_90d
        FROM cust_90
        GROUP BY cohort_month
        ORDER BY cohort_month ASC
    """
    m_rows = db.fetchall_dicts(monthly_sql)
    monthly_cohorts = []
    for r in m_rows:
        sc = int(r["sub_customers"] or 0)
        oc = int(r["onetime_customers"] or 0)
        tot = sc + oc
        monthly_cohorts.append(
            {
                "cohort_month": str(r["cohort_month"]),
                "sub_customers": sc,
                "onetime_customers": oc,
                "sub_share_pct": round(100.0 * sc / tot, 1) if tot > 0 else 0.0,
                "sub_rev_ltv_90d": _r(r["sub_rev_ltv_90d"]),
                "onetime_rev_ltv_90d": _r(r["onetime_rev_ltv_90d"]),
                "sub_margin_ltv_90d": _r(r["sub_margin_ltv_90d"]),
                "onetime_margin_ltv_90d": _r(r["onetime_margin_ltv_90d"]),
            }
        )

    return {
        "segments": segments,
        "curve": curve,
        "monthly_cohorts": monthly_cohorts,
    }


def get_pnl(
    db: Database,
    granularity: str = "monthly",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    settings = db.get_cost_settings()
    cte = _order_financials_cte(settings)

    period_order_expr = "CAST(ofin.order_date AS VARCHAR)" if granularity == "daily" else "strftime(ofin.order_date, '%Y-%m')"
    period_spend_expr = "CAST(spend_date AS VARCHAR)" if granularity == "daily" else "strftime(spend_date, '%Y-%m')"

    order_clauses = ["1=1"]
    spend_clauses = ["1=1"]
    order_params: list[Any] = []
    spend_params: list[Any] = []
    if start_date:
        order_clauses.append("ofin.order_date >= CAST(? AS DATE)")
        spend_clauses.append("spend_date >= CAST(? AS DATE)")
        order_params.append(start_date)
        spend_params.append(start_date)
    if end_date:
        order_clauses.append("ofin.order_date <= CAST(? AS DATE)")
        spend_clauses.append("spend_date <= CAST(? AS DATE)")
        order_params.append(end_date)
        spend_params.append(end_date)

    sql = f"""
        WITH {cte},
        ord_agg AS (
            SELECT
                {period_order_expr} AS period,
                COUNT(*) AS orders,
                COUNT(DISTINCT CASE WHEN ofin.order_date = cf.first_order_date THEN ofin.customer_id END) AS new_customers,
                SUM(CASE WHEN ofin.order_date > cf.first_order_date THEN 1 ELSE 0 END) AS repeat_orders,
                SUM(ofin.gross_revenue) AS gross_revenue,
                SUM(ofin.discounts) AS discounts,
                SUM(ofin.refunds) AS refunds,
                SUM(ofin.net_revenue) AS net_revenue,
                SUM(ofin.shipping_revenue) AS shipping_revenue,
                SUM(ofin.cogs) AS cogs,
                SUM(ofin.shipping_cost) AS shipping_cost,
                SUM(ofin.payment_fees) AS payment_fees,
                SUM(ofin.handling_cost) AS handling_cost,
                SUM(ofin.gross_profit) AS gross_profit
            FROM order_fin ofin
            JOIN customer_first cf ON cf.customer_id = ofin.customer_id
            WHERE {' AND '.join(order_clauses)}
            GROUP BY {period_order_expr}
        ),
        spd_agg AS (
            SELECT
                {period_spend_expr} AS period,
                SUM(spend) AS ad_spend
            FROM ad_spend
            WHERE {' AND '.join(spend_clauses)}
            GROUP BY {period_spend_expr}
        )
        SELECT
            COALESCE(o.period, s.period) AS period,
            COALESCE(o.orders, 0) AS orders,
            COALESCE(o.new_customers, 0) AS new_customers,
            COALESCE(o.repeat_orders, 0) AS repeat_orders,
            COALESCE(o.gross_revenue, 0.0) AS gross_revenue,
            COALESCE(o.discounts, 0.0) AS discounts,
            COALESCE(o.refunds, 0.0) AS refunds,
            COALESCE(o.net_revenue, 0.0) AS net_revenue,
            COALESCE(o.shipping_revenue, 0.0) AS shipping_revenue,
            COALESCE(o.cogs, 0.0) AS cogs,
            COALESCE(o.shipping_cost, 0.0) AS shipping_cost,
            COALESCE(o.payment_fees, 0.0) AS payment_fees,
            COALESCE(o.handling_cost, 0.0) AS handling_cost,
            COALESCE(o.gross_profit, 0.0) AS gross_profit,
            COALESCE(s.ad_spend, 0.0) AS ad_spend
        FROM ord_agg o
        FULL OUTER JOIN spd_agg s ON o.period = s.period
        ORDER BY period ASC
    """

    raw_rows = db.fetchall_dicts(sql, order_params + spend_params)
    rows: list[dict[str, Any]] = []

    tot = {
        "orders": 0,
        "new_customers": 0,
        "repeat_orders": 0,
        "gross_revenue": 0.0,
        "discounts": 0.0,
        "refunds": 0.0,
        "net_revenue": 0.0,
        "shipping_revenue": 0.0,
        "cogs": 0.0,
        "shipping_cost": 0.0,
        "payment_fees": 0.0,
        "handling_cost": 0.0,
        "gross_profit": 0.0,
        "ad_spend": 0.0,
        "contribution_margin": 0.0,
    }

    for r in raw_rows:
        net_rev = float(r["net_revenue"])
        gross_profit = float(r["gross_profit"])
        ad_spend = float(r["ad_spend"])
        cm = gross_profit - ad_spend
        cm_pct = round((cm / net_rev) * 100.0, 1) if net_rev > 0 else 0.0
        mer = round(net_rev / ad_spend, 2) if ad_spend > 0 else None

        rec = {
            "period": str(r["period"]),
            "orders": int(r["orders"]),
            "new_customers": int(r["new_customers"]),
            "repeat_orders": int(r["repeat_orders"]),
            "gross_revenue": round(float(r["gross_revenue"]), 2),
            "discounts": round(float(r["discounts"]), 2),
            "refunds": round(float(r["refunds"]), 2),
            "net_revenue": round(net_rev, 2),
            "shipping_revenue": round(float(r["shipping_revenue"]), 2),
            "cogs": round(float(r["cogs"]), 2),
            "shipping_cost": round(float(r["shipping_cost"]), 2),
            "payment_fees": round(float(r["payment_fees"]), 2),
            "handling_cost": round(float(r["handling_cost"]), 2),
            "gross_profit": round(gross_profit, 2),
            "ad_spend": round(ad_spend, 2),
            "contribution_margin": round(cm, 2),
            "contribution_margin_pct": cm_pct,
            "mer": mer,
        }
        rows.append(rec)

        tot["orders"] += rec["orders"]
        tot["new_customers"] += rec["new_customers"]
        tot["repeat_orders"] += rec["repeat_orders"]
        for k in (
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
        ):
            tot[k] += rec[k]

    totals = {
        **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in tot.items()},
        "contribution_margin_pct": round((tot["contribution_margin"] / tot["net_revenue"]) * 100.0, 1)
        if tot["net_revenue"] > 0
        else 0.0,
        "mer": round(tot["net_revenue"] / tot["ad_spend"], 2) if tot["ad_spend"] > 0 else None,
    }

    return {
        "granularity": granularity,
        "start_date": start_date,
        "end_date": end_date,
        "cost_settings": settings,
        "rows": rows,
        "totals": totals,
    }


def get_overview(db: Database) -> dict[str, Any]:
    summary = get_store_summary(db)
    pnl = get_pnl(db, granularity="monthly")
    cohorts = get_cohorts(db, metric="margin_ltv")
    payback = get_payback(db, group_by="channel")
    repurchase = get_repurchase(db)
    subs = get_subscriptions_comparison(db)

    totals = pnl["totals"]
    blended_payback = payback["blended"]
    cohort_summary = cohorts["summary"]

    sub_seg = next((s for s in subs["segments"] if s["segment"] == "subscription"), None)
    aov = round(totals["net_revenue"] / totals["orders"], 2) if totals["orders"] > 0 else 0.0

    return {
        "store": summary,
        "kpis": {
            "gross_revenue": totals["gross_revenue"],
            "net_revenue": totals["net_revenue"],
            "gross_profit": totals["gross_profit"],
            "ad_spend": totals["ad_spend"],
            "contribution_margin": totals["contribution_margin"],
            "contribution_margin_pct": totals["contribution_margin_pct"],
            "mer": totals["mer"],
            "orders": totals["orders"],
            "customers": summary["customer_count"],
            "aov": aov,
            "repeat_rate_pct": repurchase["summary"]["repeat_rate_pct"],
            "median_days_1_to_2": repurchase["summary"]["median_days_1_to_2"],
            "blended_cac": blended_payback["cac"] if blended_payback else 0.0,
            "blended_breakeven_day": blended_payback["breakeven_day"] if blended_payback else None,
            "blended_rev_ltv_90d": cohort_summary["revenue_ltv"]["90"] if cohort_summary else None,
            "blended_margin_ltv_90d": cohort_summary["margin_ltv"]["90"] if cohort_summary else None,
            "blended_rev_ltv_365d": cohort_summary["revenue_ltv"]["365"] if cohort_summary else None,
            "subscription_share_pct": sub_seg["customer_share_pct"] if sub_seg else 0.0,
        },
        "monthly_pnl": pnl["rows"],
        "channel_payback": [
            {
                "channel": g["group"],
                "customers": g["customers"],
                "cac": g["cac"],
                "margin_ltv_90d": g["margin_ltv_90d"],
                "margin_ltv_180d": g["margin_ltv_180d"],
                "breakeven_day": g["breakeven_day"],
                "ltv_cac_180d": g["ltv_cac_180d"],
            }
            for g in payback["groups"]
        ],
        "subscription_split": subs["segments"],
    }
