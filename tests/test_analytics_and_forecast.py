"""Unit tests for deterministic seeding, analytics math, and forecasting models."""

from __future__ import annotations

from pathlib import Path

from app.analytics import (
    get_cohorts,
    get_payback,
    get_pnl,
    get_product_journey,
    get_repurchase,
    get_subscriptions_comparison,
)
from app.db import Database
from app.forecasting import get_forecast
from app.seed import DEMO_SEED, seed_demo_database


def test_demo_seed_is_deterministic(tmp_path: Path):
    db1 = Database(tmp_path / "seed1.duckdb")
    db2 = Database(tmp_path / "seed2.duckdb")
    try:
        s1 = seed_demo_database(db1, seed=DEMO_SEED)
        s2 = seed_demo_database(db2, seed=DEMO_SEED)
        assert s1["orders"] == s2["orders"] > 1000
        assert s1["customers"] == s2["customers"] > 500

        pnl1 = get_pnl(db1, granularity="monthly")
        pnl2 = get_pnl(db2, granularity="monthly")
        assert pnl1["totals"]["net_revenue"] == pnl2["totals"]["net_revenue"]
        assert pnl1["totals"]["contribution_margin"] == pnl2["totals"]["contribution_margin"]
    finally:
        db1.close()
        db2.close()


def test_cohorts_and_payback_consistency(isolated_env):
    db = isolated_env["db"]
    cohorts = get_cohorts(db, metric="revenue_ltv")
    assert len(cohorts["cohorts"]) >= 12
    assert cohorts["summary"] is not None
    # Revenue LTV should be monotonically non-decreasing across horizons
    s_rev = cohorts["summary"]["revenue_ltv"]
    assert s_rev["0"] <= s_rev["30"] <= s_rev["60"] <= s_rev["90"] <= s_rev["180"] <= s_rev["365"]
    # Survival retention should be monotonically non-increasing
    s_ret = cohorts["summary"]["retention_pct"]
    assert s_ret["0"] == 100.0
    assert s_ret["0"] >= s_ret["30"] >= s_ret["60"] >= s_ret["90"] >= s_ret["180"] >= s_ret["365"]

    pb = get_payback(db, group_by="channel")
    assert len(pb["groups"]) >= 4
    assert pb["blended"]["cac"] > 0
    assert pb["blended"]["breakeven_day"] is not None and pb["blended"]["breakeven_day"] > 0


def test_repurchase_journeys_and_subscriptions(isolated_env):
    db = isolated_env["db"]
    rep = get_repurchase(db)
    assert 10.0 < rep["summary"]["repeat_rate_pct"] < 95.0
    assert rep["summary"]["median_days_1_to_2"] is not None
    assert len(rep["histogram"]) == 8

    j = get_product_journey(db)
    assert j["summary"]["total_repeat_journeys"] > 100
    assert len(j["sankey"]["nodes"]) > 0
    assert len(j["sankey"]["links"]) > 0

    subs = get_subscriptions_comparison(db)
    assert len(subs["segments"]) == 2
    sub_seg = next(s for s in subs["segments"] if s["segment"] == "subscription")
    ot_seg = next(s for s in subs["segments"] if s["segment"] == "one_time")
    assert sub_seg["revenue_ltv"]["180"] > ot_seg["revenue_ltv"]["180"]


def test_forecast_returns_intervals_and_clv_cohorts(isolated_env):
    db = isolated_env["db"]
    fc = get_forecast(db, horizon_days=90)
    assert fc["is_estimate"] is True
    assert fc["history_days"] >= 500
    rev_sum = fc["revenue_forecast"]["summary"]
    assert rev_sum["forecast_lower_95_total"] <= rev_sum["forecast_lower_80_total"] <= rev_sum["forecast_total_revenue"]
    assert rev_sum["forecast_total_revenue"] <= rev_sum["forecast_upper_80_total"] <= rev_sum["forecast_upper_95_total"]

    clv_cohorts = fc["clv_model"]["cohorts"]
    assert len(clv_cohorts) >= 12
    for row in clv_cohorts:
        assert row["predicted_ltv_90d_p10"] <= row["predicted_ltv_90d"] <= row["predicted_ltv_90d_p90"]
        assert row["predicted_ltv_365d_p10"] <= row["predicted_ltv_365d"] <= row["predicted_ltv_365d_p90"]
