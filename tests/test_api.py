"""End-to-end API tests covering every route, CRUD flow, CSV export, Shopify sync, and bad input."""

from __future__ import annotations

import httpx
import pytest


def test_health_and_overview(client):
    h = client.get("/api/health")
    assert h.status_code == 200
    hd = h.json()
    assert hd["status"] == "ok"
    assert hd["is_demo_data"] is True
    assert hd["live_keys_configured"] is False
    assert hd["order_count"] > 1000

    ov = client.get("/api/overview")
    assert ov.status_code == 200
    ovd = ov.json()
    assert ovd["kpis"]["net_revenue"] > 0
    assert len(ovd["monthly_pnl"]) >= 12
    assert len(ovd["channel_payback"]) >= 4


def test_all_analytics_routes_and_csv_exports(client):
    json_routes = [
        "/api/cohorts?metric=revenue_ltv",
        "/api/cohorts?metric=margin_ltv&order_type=subscription",
        "/api/cohorts?metric=retention_pct&channel=Meta%20Ads",
        "/api/payback?group_by=channel",
        "/api/payback?group_by=cohort",
        "/api/ad-spend",
        "/api/repurchase",
        "/api/product-journey",
        "/api/subscriptions",
        "/api/pnl?granularity=monthly",
        "/api/pnl?granularity=daily&start_date=2026-10-01&end_date=2026-11-30",
        "/api/sku-costs",
        "/api/cost-settings",
        "/api/forecast?horizon_days=90",
        "/api/settings",
    ]
    for path in json_routes:
        resp = client.get(path)
        assert resp.status_code == 200, f"GET {path} failed: {resp.text}"

    csv_routes = [
        "/api/cohorts?metric=revenue_ltv&format=csv",
        "/api/payback?group_by=channel&format=csv",
        "/api/ad-spend?format=csv",
        "/api/repurchase?format=csv",
        "/api/product-journey?format=csv",
        "/api/subscriptions?format=csv",
        "/api/pnl?granularity=monthly&format=csv",
        "/api/sku-costs?format=csv",
        "/api/forecast?horizon_days=90&table=revenue&format=csv",
        "/api/forecast?horizon_days=90&table=clv&format=csv",
        "/api/data/template",
    ]
    for path in csv_routes:
        resp = client.get(path)
        assert resp.status_code == 200, f"CSV GET {path} failed: {resp.text}"
        assert "text/csv" in resp.headers["content-type"]
        lines = [ln for ln in resp.text.splitlines() if ln.strip()]
        assert len(lines) >= 2, f"CSV {path} unexpectedly empty"


def test_ad_spend_crud_and_bad_input(client):
    create = client.post(
        "/api/ad-spend",
        json={"spend_date": "2026-11-28", "channel": "Meta Ads", "spend": 420.5, "notes": "BFCM test"},
    )
    assert create.status_code == 201
    item = create.json()["item"]
    spend_id = item["id"]
    assert item["spend"] == 420.5

    upd = client.put(
        f"/api/ad-spend/{spend_id}",
        json={"spend_date": "2026-11-29", "channel": "Google Ads", "spend": 510.25, "notes": "Updated"},
    )
    assert upd.status_code == 200
    assert upd.json()["item"]["channel"] == "Google Ads"

    dele = client.delete(f"/api/ad-spend/{spend_id}")
    assert dele.status_code == 200
    assert dele.json()["deleted"] == spend_id

    # Missing ID -> 404
    assert client.delete(f"/api/ad-spend/{spend_id}").status_code == 404
    assert (
        client.put(
            "/api/ad-spend/does_not_exist",
            json={"spend_date": "2026-11-29", "channel": "Meta Ads", "spend": 100.0},
        ).status_code
        == 404
    )

    # Bad input -> 4xx
    assert (
        client.post(
            "/api/ad-spend",
            json={"spend_date": "not-a-date", "channel": "Meta Ads", "spend": 100.0},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/ad-spend",
            json={"spend_date": "2026-11-29", "channel": "Meta Ads", "spend": -50.0},
        ).status_code
        == 422
    )


def test_sku_costs_and_cost_settings_crud(client):
    created = client.post(
        "/api/sku-costs",
        json={
            "sku": "SOL-TEST-99",
            "product_name": "Test Electrolyte Bundle",
            "category": "Bundles",
            "unit_price": 80.0,
            "cogs": 18.5,
        },
    )
    assert created.status_code == 201
    assert created.json()["item"]["sku"] == "SOL-TEST-99"

    updated = client.put(
        "/api/sku-costs/SOL-TEST-99",
        json={
            "product_name": "Test Electrolyte Bundle v2",
            "category": "Bundles",
            "unit_price": 84.0,
            "cogs": 19.0,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["item"]["cogs"] == 19.0

    deleted = client.delete("/api/sku-costs/SOL-TEST-99")
    assert deleted.status_code == 200
    assert client.delete("/api/sku-costs/SOL-TEST-99").status_code == 404

    # Cost settings update impacts P&L
    before_pnl = client.get("/api/pnl?granularity=monthly").json()["totals"]["gross_profit"]
    cs_resp = client.put(
        "/api/cost-settings",
        json={"shipping_cost_per_order": 9.5, "payment_fee_pct": 0.035},
    )
    assert cs_resp.status_code == 200
    after_pnl = client.get("/api/pnl?granularity=monthly").json()["totals"]["gross_profit"]
    assert after_pnl < before_pnl

    # Bad cost setting payload -> 4xx
    assert client.put("/api/cost-settings", json={}).status_code == 400
    assert client.put("/api/cost-settings", json={"payment_fee_pct": 0.99}).status_code == 422


def test_csv_upload_and_demo_reset(client):
    csv_payload = (
        "Name,Email,Created at,Subtotal,Shipping,Total,Discount Amount,Refunded Amount,Lineitem quantity,Lineitem name,Lineitem price,Lineitem sku,Tags,Source\n"
        "#9001,alice@example.com,2026-08-01 10:00:00,60.00,5.00,65.00,0.00,0.00,1,Hydration Tub,60.00,HYD-01,meta_ads,Meta Ads\n"
        "#9001,,,,,,,,1,Shaker Bottle,20.00,SHK-01,,\n"
        "#9002,alice@example.com,2026-09-05 12:00:00,54.00,0.00,54.00,6.00,0.00,1,Hydration Tub,60.00,HYD-01,subscription,Meta Ads\n"
    ).encode("utf-8")

    up = client.post(
        "/api/data/upload-csv",
        files={"file": ("orders.csv", csv_payload, "text/csv")},
        data={"mode": "replace"},
    )
    assert up.status_code == 200
    body = up.json()
    assert body["orders_imported"] == 2
    assert body["line_items_imported"] == 3
    assert body["customers_imported"] == 1

    # Bad CSV inputs -> 400
    assert (
        client.post(
            "/api/data/upload-csv",
            files={"file": ("empty.csv", b"", "text/csv")},
            data={"mode": "replace"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/data/upload-csv",
            files={"file": ("bad.csv", b"colA,colB\n1,2\n", "text/csv")},
            data={"mode": "replace"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/data/upload-csv",
            files={"file": ("badmode.csv", csv_payload, "text/csv")},
            data={"mode": "drop_tables"},
        ).status_code
        == 400
    )

    # Reset back to deterministic demo store
    rst = client.post("/api/data/reset-demo")
    assert rst.status_code == 200
    assert rst.json()["orders"] > 1000


def test_settings_masking_and_injection_rejection(client):
    # Reject newline / .env injection
    inj = client.post(
        "/api/settings",
        json={"values": {"BRAND_NAME": "Good\nSHOPIFY_ACCESS_TOKEN=evil"}},
    )
    assert inj.status_code == 400

    # Reject unknown key
    unk = client.post("/api/settings", json={"values": {"EVIL_KEY": "123"}})
    assert unk.status_code == 400

    # Reject invalid domain with https://
    bad_dom = client.post(
        "/api/settings",
        json={"values": {"SHOPIFY_STORE_DOMAIN": "https://bad.myshopify.com/admin"}},
    )
    assert bad_dom.status_code == 400

    # Valid save masks secrets and never echoes raw token back
    secret = "shpat_test_secret_token_987654321"
    ok = client.post(
        "/api/settings",
        json={
            "values": {
                "BRAND_NAME": "Apex DTC",
                "SHOPIFY_STORE_DOMAIN": "apex-dtc.myshopify.com",
                "SHOPIFY_ACCESS_TOKEN": secret,
            }
        },
    )
    assert ok.status_code == 200
    assert secret not in ok.text
    token_row = next(s for s in ok.json()["settings"] if s["key"] == "SHOPIFY_ACCESS_TOKEN")
    assert token_row["configured"] is True
    assert "••••••" in token_row["masked_value"]
    assert ok.json()["live_keys_configured"] is True

    # GET /api/settings also masks secrets
    get_s = client.get("/api/settings")
    assert get_s.status_code == 200
    assert secret not in get_s.text


def test_shopify_sync_validation_and_error_mapping(client, monkeypatch: pytest.MonkeyPatch):
    # Unconfigured -> 400
    r0 = client.post("/api/data/sync-shopify", json={"mode": "replace"})
    assert r0.status_code == 400

    # Configure fake credentials
    client.post(
        "/api/settings",
        json={
            "values": {
                "SHOPIFY_STORE_DOMAIN": "demo-shop.myshopify.com",
                "SHOPIFY_ACCESS_TOKEN": "shpat_mock_token_123456",
            }
        },
    )

    class _MockResponse:
        def __init__(self, status_code: int, payload=None, headers=None):
            self.status_code = status_code
            self._payload = payload or {}
            self.headers = headers or {}

        def json(self):
            return self._payload

    # 401 unauthorized -> 401
    def _mock_401(self, *args, **kwargs):
        return _MockResponse(401, {"errors": "Invalid API key"})

    monkeypatch.setattr(httpx.Client, "get", _mock_401)
    r401 = client.post("/api/data/sync-shopify", json={"mode": "replace"})
    assert r401.status_code == 401

    # Timeout / network error -> 502 (never 500)
    def _mock_timeout(self, *args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(httpx.Client, "get", _mock_timeout)
    r502 = client.post("/api/data/sync-shopify", json={"mode": "replace"})
    assert r502.status_code == 502

    # Valid response -> 200 and ingests orders
    def _mock_ok(self, *args, **kwargs):
        return _MockResponse(
            200,
            {
                "orders": [
                    {
                        "id": 555001,
                        "name": "#555001",
                        "email": "live.buyer@example.com",
                        "created_at": "2026-10-10T14:20:00Z",
                        "subtotal_price": "74.00",
                        "total_discounts": "0.00",
                        "tags": "meta_ads",
                        "source_name": "web",
                        "customer": {"id": 991, "email": "live.buyer@example.com"},
                        "shipping_lines": [{"price": "0.00"}],
                        "refunds": [],
                        "line_items": [
                            {"sku": "SOL-HYD-60", "title": "Daily Electrolytes (60-Pack)", "quantity": 1, "price": "74.00"}
                        ],
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.Client, "get", _mock_ok)
    r_ok = client.post("/api/data/sync-shopify", json={"mode": "replace"})
    assert r_ok.status_code == 200
    assert r_ok.json()["orders_imported"] == 1
    assert r_ok.json()["data_source"] == "shopify"


def test_bad_query_params_and_unknown_api_routes_return_4xx(client):
    assert client.get("/api/cohorts?metric=bogus").status_code == 422
    assert client.get("/api/payback?group_by=invalid").status_code == 422
    assert client.get("/api/pnl?granularity=yearly").status_code == 422
    assert client.get("/api/pnl?start_date=bad-date").status_code == 400
    assert client.get("/api/pnl?start_date=2026-12-01&end_date=2026-01-01").status_code == 400
    assert client.get("/api/forecast?horizon_days=999").status_code == 422
    assert client.get("/api/nonexistent-route").status_code == 404
