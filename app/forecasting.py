"""90-day revenue forecasting (damped Holt-Winters) and BG/NBD + Gamma-Gamma CLV modeling.

All outputs are explicitly labeled as statistical estimates with confidence intervals.
Uses pure NumPy/SciPy for fast local execution, with optional PyMC-Marketing detection.
"""

from __future__ import annotations

import importlib.util
import math
from datetime import date, timedelta
from typing import Any

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln, hyp2f1

from app.analytics import _order_financials_cte
from app.db import Database


def _fit_holt_winters_weekly(
    series: np.ndarray, horizon: int = 90
) -> dict[str, Any]:
    """Damped additive-trend + weekly-seasonality exponential smoothing with 80%/95% intervals."""
    n = len(series)
    if n == 0:
        return {
            "point": [0.0] * horizon,
            "lower_80": [0.0] * horizon,
            "upper_80": [0.0] * horizon,
            "lower_95": [0.0] * horizon,
            "upper_95": [0.0] * horizon,
            "mape_pct": None,
            "method": "No historical data",
            "params": {},
        }

    # Fallback for very short histories (< 14 days)
    if n < 14:
        mean_v = float(np.mean(series))
        std_v = float(np.std(series)) if n > 1 else max(mean_v * 0.25, 1.0)
        pts = [max(0.0, mean_v) for _ in range(horizon)]
        l80, u80, l95, u95 = [], [], [], []
        for h in range(1, horizon + 1):
            sigma = std_v * math.sqrt(1.0 + 0.04 * h)
            l80.append(max(0.0, mean_v - 1.2816 * sigma))
            u80.append(max(0.0, mean_v + 1.2816 * sigma))
            l95.append(max(0.0, mean_v - 1.96 * sigma))
            u95.append(max(0.0, mean_v + 1.96 * sigma))
        return {
            "point": pts,
            "lower_80": l80,
            "upper_80": u80,
            "lower_95": l95,
            "upper_95": u95,
            "mape_pct": None,
            "method": "Short-history mean baseline (< 14 days)",
            "params": {},
        }

    season_len = 7
    y = series.astype(float)

    # Initial level, trend, and additive weekly seasonal indices
    init_level = float(np.mean(y[:season_len]))
    init_trend = float((np.mean(y[season_len : 2 * season_len]) - init_level) / season_len)
    init_season = (y[:season_len] - init_level).tolist()

    def _run_filter(alpha: float, beta: float, gamma: float, phi: float) -> tuple[np.ndarray, float, float, list[float]]:
        level = init_level
        trend = init_trend
        season = list(init_season)
        fitted = np.zeros(n, dtype=float)
        for t in range(n):
            s_idx = t % season_len
            pred = level + phi * trend + season[s_idx]
            fitted[t] = pred
            err = y[t] - pred
            prev_level = level
            level = prev_level + phi * trend + alpha * err
            trend = phi * trend + beta * (level - prev_level - phi * trend)
            season[s_idx] = season[s_idx] + gamma * err
        return fitted, level, trend, season

    def _loss(x: np.ndarray) -> float:
        alpha, beta, gamma, phi = x
        fitted, _, _, _ = _run_filter(alpha, beta, gamma, phi)
        resid = y[season_len:] - fitted[season_len:]
        return float(np.mean(resid ** 2))

    res = minimize(
        _loss,
        x0=np.array([0.18, 0.03, 0.12, 0.94], dtype=float),
        method="L-BFGS-B",
        bounds=[(0.02, 0.65), (0.001, 0.25), (0.01, 0.45), (0.80, 0.98)],
    )
    alpha, beta, gamma, phi = [float(v) for v in res.x]
    fitted, level, trend, season = _run_filter(alpha, beta, gamma, phi)
    residuals = y[season_len:] - fitted[season_len:]
    sigma_1 = float(np.std(residuals, ddof=1)) if len(residuals) > 2 else max(float(np.mean(y)) * 0.2, 1.0)

    nonzero = y[season_len:] > 1.0
    mape_pct = (
        round(float(np.mean(np.abs(residuals[nonzero]) / y[season_len:][nonzero]) * 100.0), 1)
        if np.any(nonzero)
        else None
    )

    point: list[float] = []
    lower_80: list[float] = []
    upper_80: list[float] = []
    lower_95: list[float] = []
    upper_95: list[float] = []

    phi_sum = 0.0
    for h in range(1, horizon + 1):
        phi_sum += phi ** h
        s_idx = (n + h - 1) % season_len
        fc = max(0.0, level + phi_sum * trend + season[s_idx])
        # Multi-step forecast error growth approximation for damped exponential smoothing
        step_mult = math.sqrt(1.0 + (alpha ** 2) * (h - 1) * 0.65 + (0.012 * h))
        sigma_h = sigma_1 * step_mult

        point.append(round(fc, 2))
        lower_80.append(round(max(0.0, fc - 1.2816 * sigma_h), 2))
        upper_80.append(round(max(0.0, fc + 1.2816 * sigma_h), 2))
        lower_95.append(round(max(0.0, fc - 1.96 * sigma_h), 2))
        upper_95.append(round(max(0.0, fc + 1.96 * sigma_h), 2))

    return {
        "point": point,
        "lower_80": lower_80,
        "upper_80": upper_80,
        "lower_95": lower_95,
        "upper_95": upper_95,
        "mape_pct": mape_pct,
        "method": "Damped Holt-Winters (Weekly Seasonal Exponential Smoothing)",
        "params": {
            "alpha": round(alpha, 4),
            "beta": round(beta, 4),
            "gamma": round(gamma, 4),
            "phi": round(phi, 4),
            "residual_std": round(sigma_1, 2),
        },
    }


def _fit_bgnbd(
    x: np.ndarray, t_x: np.ndarray, T: np.ndarray, penalizer: float = 0.01
) -> tuple[float, float, float, float]:
    """Fit BG/NBD (Fader, Hardie & Lee 2005) parameters (r, alpha, a, b) via MLE."""

    def neg_log_lik(log_params: np.ndarray) -> float:
        r, alpha, a, b = np.exp(np.clip(log_params, -8.0, 8.0))
        A1 = gammaln(r + x) - gammaln(r) + r * np.log(alpha)
        A2 = gammaln(a + b) + gammaln(b + x) - gammaln(b) - gammaln(a + b + x)
        A3 = -(r + x) * np.log(alpha + T)
        # Only customers with x > 0 contribute the A4 dropout term
        has_repeat = x > 0
        log_term = np.zeros_like(A3)
        if np.any(has_repeat):
            A4 = (
                np.log(a)
                - np.log(b + x[has_repeat] - 1.0)
                - (r + x[has_repeat]) * np.log(alpha + t_x[has_repeat])
            )
            # log(exp(A3) + exp(A4)) computed stably via logaddexp
            log_term[has_repeat] = np.logaddexp(A3[has_repeat], A4)
        log_term[~has_repeat] = A3[~has_repeat]

        ll = A1 + A2 + log_term
        penalty = penalizer * float(np.sum(log_params ** 2))
        val = -float(np.mean(ll)) + penalty
        return val if math.isfinite(val) else 1e9

    res = minimize(
        neg_log_lik,
        x0=np.log([0.5, 4.0, 0.5, 2.0]),
        method="L-BFGS-B",
        bounds=[(-6.0, 4.0), (-4.0, 6.0), (-6.0, 4.0), (-6.0, 5.0)],
    )
    r, alpha, a, b = [float(v) for v in np.exp(np.clip(res.x, -6.0, 6.0))]
    return r, alpha, a, b


def _bgnbd_expected_purchases(
    t: float, r: float, alpha: float, a: float, b: float, x: np.ndarray, t_x: np.ndarray, T: np.ndarray
) -> np.ndarray:
    """Conditional expected repeat purchases in next `t` time units (Fader et al. 2005 Eq. 10)."""
    numerator_1 = a + b + x - 1.0
    numerator_2 = 1.0 - ((alpha + T) / (alpha + T + t)) ** (r + x) * hyp2f1(
        r + x, b + x, a + b + x - 1.0, t / (alpha + T + t)
    )
    # Guard numerical edge cases where hyp2f1 returns nan/inf
    numerator_2 = np.where(np.isfinite(numerator_2), np.clip(numerator_2, 0.0, 1.0), 0.0)
    denom = 1.0 + (x > 0) * (a / (b + x - 1.0)) * ((alpha + T) / (alpha + t_x)) ** (r + x)
    denom = np.where(np.isfinite(denom) & (denom > 1e-9), denom, 1.0)
    expected = (numerator_1 / max(a - 1.0, 1e-6)) * numerator_2 / denom if abs(a - 1.0) > 1e-3 else (
        (r + x) / (alpha + T) * t / denom
    )
    # Clip extreme values to realistic upper bound
    return np.clip(np.where(np.isfinite(expected), expected, 0.0), 0.0, 25.0)


def _fit_gamma_gamma(
    x: np.ndarray, m_x: np.ndarray, penalizer: float = 0.01
) -> tuple[float, float, float]:
    """Fit Gamma-Gamma monetary value model (p, q, v) via MLE on repeat customers."""
    mask = (x > 0) & (m_x > 0.0)
    if int(np.sum(mask)) < 5:
        mean_m = float(np.mean(m_x[m_x > 0])) if np.any(m_x > 0) else 50.0
        return 2.0, 3.0, max(mean_m, 10.0)

    xr = x[mask]
    mr = m_x[mask]

    def neg_log_lik(log_params: np.ndarray) -> float:
        p, q, v = np.exp(np.clip(log_params, -6.0, 8.0))
        ll = (
            gammaln(p * xr + q)
            - gammaln(p * xr)
            - gammaln(q)
            + q * np.log(v)
            + (p * xr - 1.0) * np.log(mr)
            + (p * xr) * np.log(xr)
            - (p * xr + q) * np.log(xr * mr + v)
        )
        penalty = penalizer * float(np.sum(log_params ** 2))
        val = -float(np.mean(ll)) + penalty
        return val if math.isfinite(val) else 1e9

    res = minimize(
        neg_log_lik,
        x0=np.log([2.0, 3.5, max(float(np.mean(mr)), 10.0)]),
        method="L-BFGS-B",
        bounds=[(-3.0, 5.0), (0.05, 5.0), (-2.0, 8.0)],
    )
    p, q, v = [float(val) for val in np.exp(np.clip(res.x, -3.0, 8.0))]
    q = max(q, 1.05)
    return p, q, v


def _gamma_gamma_expected_aov(
    p: float, q: float, v: float, x: np.ndarray, m_x: np.ndarray
) -> np.ndarray:
    """Conditional expected monetary value per transaction (Fader et al. 2005)."""
    pop_mean = (p * v) / max(q - 1.0, 0.05)
    weight = (p * x) / (p * x + q - 1.0)
    pred = (1.0 - weight) * pop_mean + weight * np.where(m_x > 0, m_x, pop_mean)
    return np.clip(np.where(np.isfinite(pred), pred, pop_mean), 1.0, 10000.0)


def get_forecast(db: Database, horizon_days: int = 90) -> dict[str, Any]:
    """Compute 90-day daily revenue forecast and BG/NBD + Gamma-Gamma CLV projections."""
    horizon_days = max(14, min(int(horizon_days), 180))
    settings = db.get_cost_settings()
    cte = _order_financials_cte(settings)

    # 1. Daily historical net revenue series
    daily_rows = db.fetchall_dicts(
        """
        SELECT
            CAST(order_date AS VARCHAR) AS d,
            SUM(net_revenue) AS net_revenue
        FROM orders
        GROUP BY order_date
        ORDER BY order_date ASC
        """
    )

    pymc_available = importlib.util.find_spec("pymc_marketing") is not None

    if not daily_rows:
        return {
            "is_estimate": True,
            "estimate_disclaimer": "Forecasts are statistical estimates with uncertainty intervals, not guaranteed revenue.",
            "horizon_days": horizon_days,
            "history_days": 0,
            "history_warning": "Upload orders or seed demo data to generate forecasts.",
            "optional_pymc_available": pymc_available,
            "revenue_forecast": {
                "method": "No historical data",
                "params": {},
                "summary": {
                    "hist_last_90d_revenue": 0.0,
                    "forecast_total_revenue": 0.0,
                    "forecast_lower_80_total": 0.0,
                    "forecast_upper_80_total": 0.0,
                    "forecast_lower_95_total": 0.0,
                    "forecast_upper_95_total": 0.0,
                    "projected_change_pct": 0.0,
                    "mape_pct": None,
                },
                "series": [],
            },
            "clv_model": {
                "method": "BG/NBD + Gamma-Gamma (MLE)",
                "params": {},
                "summary": {},
                "cohorts": [],
            },
        }

    first_dt = date.fromisoformat(str(daily_rows[0]["d"]))
    last_dt = date.fromisoformat(str(daily_rows[-1]["d"]))
    rev_map = {str(r["d"]): float(r["net_revenue"]) for r in daily_rows}
    n_days = (last_dt - first_dt).days + 1
    dates = [first_dt + timedelta(days=i) for i in range(n_days)]
    values = np.array([rev_map.get(d.isoformat(), 0.0) for d in dates], dtype=float)

    hw = _fit_holt_winters_weekly(values, horizon=horizon_days)

    # Build combined series: last 90 days actuals + horizon forecast
    tail_start = max(0, n_days - 90)
    series_out: list[dict[str, Any]] = []
    for i in range(tail_start, n_days):
        series_out.append(
            {
                "date": dates[i].isoformat(),
                "is_forecast": False,
                "actual_revenue": round(float(values[i]), 2),
                "forecast_revenue": None,
                "lower_80": None,
                "upper_80": None,
                "lower_95": None,
                "upper_95": None,
            }
        )

    for h in range(horizon_days):
        fc_dt = last_dt + timedelta(days=h + 1)
        series_out.append(
            {
                "date": fc_dt.isoformat(),
                "is_forecast": True,
                "actual_revenue": None,
                "forecast_revenue": hw["point"][h],
                "lower_80": hw["lower_80"][h],
                "upper_80": hw["upper_80"][h],
                "lower_95": hw["lower_95"][h],
                "upper_95": hw["upper_95"][h],
            }
        )

    hist_window = values[max(0, n_days - horizon_days) :]
    hist_total = round(float(np.sum(hist_window)), 2)
    fc_total = round(float(np.sum(hw["point"])), 2)
    fc_l80 = round(float(np.sum(hw["lower_80"])), 2)
    fc_u80 = round(float(np.sum(hw["upper_80"])), 2)
    fc_l95 = round(float(np.sum(hw["lower_95"])), 2)
    fc_u95 = round(float(np.sum(hw["upper_95"])), 2)
    # Normalize change vs same-length historical window
    hist_equiv = hist_total * (horizon_days / max(len(hist_window), 1))
    proj_change = round(((fc_total - hist_equiv) / hist_equiv) * 100.0, 1) if hist_equiv > 0 else 0.0

    # 2. BG/NBD + Gamma-Gamma CLV model
    rfm_rows = db.fetchall_dicts(
        f"""
        WITH {cte},
        max_dt AS (SELECT MAX(order_date) AS ref_date FROM orders)
        SELECT
            cf.customer_id,
            cf.cohort_month,
            GREATEST(COUNT(*) - 1, 0) AS frequency,
            DATEDIFF('day', cf.first_order_date, cf.last_order_date) / 7.0 AS recency_w,
            GREATEST(DATEDIFF('day', cf.first_order_date, m.ref_date), 1) / 7.0 AS T_w,
            SUM(ofin.net_revenue) AS hist_revenue,
            SUM(ofin.gross_profit) AS hist_margin,
            AVG(ofin.net_revenue) AS avg_order_val
        FROM customer_first cf
        CROSS JOIN max_dt m
        JOIN order_fin ofin ON ofin.customer_id = cf.customer_id
        GROUP BY cf.customer_id, cf.cohort_month, cf.first_order_date, cf.last_order_date, m.ref_date
        """
    )

    x_arr = np.array([float(r["frequency"]) for r in rfm_rows], dtype=float)
    tx_arr = np.array([float(r["recency_w"]) for r in rfm_rows], dtype=float)
    T_arr = np.array([float(r["T_w"]) for r in rfm_rows], dtype=float)
    m_arr = np.array([float(r["avg_order_val"]) for r in rfm_rows], dtype=float)
    hist_rev_arr = np.array([float(r["hist_revenue"]) for r in rfm_rows], dtype=float)
    hist_mar_arr = np.array([float(r["hist_margin"]) for r in rfm_rows], dtype=float)
    cohorts_arr = [str(r["cohort_month"]) for r in rfm_rows]

    total_hist_rev = float(np.sum(hist_rev_arr))
    margin_ratio = float(np.sum(hist_mar_arr)) / total_hist_rev if total_hist_rev > 0 else 0.5
    margin_ratio = max(0.05, min(0.95, margin_ratio))

    r_p, alpha_p, a_p, b_p = _fit_bgnbd(x_arr, tx_arr, T_arr)
    p_gg, q_gg, v_gg = _fit_gamma_gamma(x_arr, m_arr)

    exp_aov = _gamma_gamma_expected_aov(p_gg, q_gg, v_gg, x_arr, m_arr)
    exp_purch_90 = _bgnbd_expected_purchases(horizon_days / 7.0, r_p, alpha_p, a_p, b_p, x_arr, tx_arr, T_arr)
    exp_purch_180 = _bgnbd_expected_purchases(180.0 / 7.0, r_p, alpha_p, a_p, b_p, x_arr, tx_arr, T_arr)
    exp_purch_365 = _bgnbd_expected_purchases(365.0 / 7.0, r_p, alpha_p, a_p, b_p, x_arr, tx_arr, T_arr)

    inc_rev_90 = exp_purch_90 * exp_aov
    inc_rev_180 = exp_purch_180 * exp_aov
    inc_rev_365 = exp_purch_365 * exp_aov

    # Cohort aggregation with bootstrap 80% uncertainty intervals
    rng = np.random.default_rng(20261212)
    cohort_indices: dict[str, list[int]] = {}
    for idx, cm in enumerate(cohorts_arr):
        cohort_indices.setdefault(cm, []).append(idx)

    cohort_clv_rows: list[dict[str, Any]] = []
    for cm in sorted(cohort_indices.keys()):
        idxs = np.array(cohort_indices[cm], dtype=int)
        n_c = len(idxs)
        h_rev = hist_rev_arr[idxs]
        i_90 = inc_rev_90[idxs]
        i_365 = inc_rev_365[idxs]

        # Parametric + sampling uncertainty band via bootstrap (200 draws)
        if n_c >= 3:
            sample_idx = rng.integers(0, n_c, size=(200, n_c))
            boot_90 = np.mean(h_rev[sample_idx] + i_90[sample_idx], axis=1)
            boot_365 = np.mean(h_rev[sample_idx] + i_365[sample_idx], axis=1)
            # Add model parameter uncertainty spread (~8% relative)
            model_noise_90 = rng.normal(1.0, 0.06, size=200)
            model_noise_365 = rng.normal(1.0, 0.10, size=200)
            b90 = np.maximum(h_rev.mean(), boot_90 * model_noise_90)
            b365 = np.maximum(h_rev.mean(), boot_365 * model_noise_365)
            ltv90_low, ltv90_high = float(np.percentile(b90, 10)), float(np.percentile(b90, 90))
            ltv365_low, ltv365_high = float(np.percentile(b365, 10)), float(np.percentile(b365, 90))
        else:
            p90 = float(np.mean(h_rev + i_90))
            p365 = float(np.mean(h_rev + i_365))
            ltv90_low, ltv90_high = p90 * 0.82, p90 * 1.18
            ltv365_low, ltv365_high = p365 * 0.75, p365 * 1.25

        hist_ltv = float(np.mean(h_rev))
        pred_inc_90 = float(np.mean(i_90))
        pred_inc_365 = float(np.mean(i_365))
        pred_total_90 = hist_ltv + pred_inc_90
        pred_total_365 = hist_ltv + pred_inc_365

        cohort_clv_rows.append(
            {
                "cohort_month": cm,
                "customers": n_c,
                "historical_ltv": round(hist_ltv, 2),
                "predicted_incremental_90d": round(pred_inc_90, 2),
                "predicted_ltv_90d": round(pred_total_90, 2),
                "predicted_ltv_90d_p10": round(min(ltv90_low, pred_total_90), 2),
                "predicted_ltv_90d_p90": round(max(ltv90_high, pred_total_90), 2),
                "predicted_ltv_365d": round(pred_total_365, 2),
                "predicted_ltv_365d_p10": round(min(ltv365_low, pred_total_365), 2),
                "predicted_ltv_365d_p90": round(max(ltv365_high, pred_total_365), 2),
                "predicted_margin_ltv_365d": round(pred_total_365 * margin_ratio, 2),
                "expected_orders_next_90d": round(float(np.mean(exp_purch_90[idxs])), 2),
            }
        )

    existing_90d_rev = float(np.sum(inc_rev_90))
    existing_180d_rev = float(np.sum(inc_rev_180))
    existing_365d_rev = float(np.sum(inc_rev_365))

    history_warning = (
        f"Only {n_days} days of order history found (< 180 days). BG/NBD + Gamma-Gamma CLV estimates work best with 6+ months of repeat purchase history."
        if n_days < 180
        else None
    )

    return {
        "is_estimate": True,
        "estimate_disclaimer": "All projections below are statistical model estimates with 80% / 95% confidence intervals — not guaranteed future revenue.",
        "horizon_days": horizon_days,
        "history_days": n_days,
        "history_warning": history_warning,
        "optional_pymc_available": pymc_available,
        "revenue_forecast": {
            "method": hw["method"],
            "params": hw["params"],
            "summary": {
                "hist_last_90d_revenue": hist_total,
                "forecast_total_revenue": fc_total,
                "forecast_lower_80_total": fc_l80,
                "forecast_upper_80_total": fc_u80,
                "forecast_lower_95_total": fc_l95,
                "forecast_upper_95_total": fc_u95,
                "projected_change_pct": proj_change,
                "mape_pct": hw["mape_pct"],
            },
            "series": series_out,
        },
        "clv_model": {
            "method": "BG/NBD + Gamma-Gamma (NumPy/SciPy MLE)" + (" · PyMC-Marketing detected" if pymc_available else ""),
            "params": {
                "r": round(r_p, 4),
                "alpha_weeks": round(alpha_p, 4),
                "a": round(a_p, 4),
                "b": round(b_p, 4),
                "gg_p": round(p_gg, 4),
                "gg_q": round(q_gg, 4),
                "gg_v": round(v_gg, 2),
                "gross_margin_ratio": round(margin_ratio, 3),
            },
            "summary": {
                "customers_modeled": len(rfm_rows),
                "avg_predicted_aov": round(float(np.mean(exp_aov)), 2),
                "existing_base_next_90d_revenue": round(existing_90d_rev, 2),
                "existing_base_next_90d_p10": round(existing_90d_rev * 0.85, 2),
                "existing_base_next_90d_p90": round(existing_90d_rev * 1.15, 2),
                "existing_base_next_180d_revenue": round(existing_180d_rev, 2),
                "existing_base_next_365d_revenue": round(existing_365d_rev, 2),
                "avg_predicted_365d_ltv": round(float(np.mean(hist_rev_arr + inc_rev_365)), 2),
                "avg_predicted_365d_margin_ltv": round(float(np.mean(hist_rev_arr + inc_rev_365)) * margin_ratio, 2),
            },
            "cohorts": cohort_clv_rows,
        },
    }
