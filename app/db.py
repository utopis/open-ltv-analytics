"""Thread-safe DuckDB warehouse layer for Open LTV Analytics."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from app.config import get_default_cost_settings, get_duckdb_path


class Database:
    """Embedded DuckDB database wrapper with connection caching and thread safety."""

    _instances: dict[str, "Database"] = {}
    _registry_lock = threading.Lock()

    def __init__(self, db_path: Path | str | None = None) -> None:
        resolved = Path(db_path).resolve() if db_path is not None else get_duckdb_path()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = resolved
        self._lock = threading.RLock()
        self._conn = duckdb.connect(str(self.db_path))
        self._init_schema()

    @classmethod
    def get_instance(cls, db_path: Path | str | None = None) -> "Database":
        resolved = str(Path(db_path).resolve() if db_path is not None else get_duckdb_path())
        with cls._registry_lock:
            inst = cls._instances.get(resolved)
            if inst is None:
                inst = cls(resolved)
                cls._instances[resolved] = inst
            return inst

    @classmethod
    def close_all(cls) -> None:
        with cls._registry_lock:
            for inst in cls._instances.values():
                inst.close()
            cls._instances.clear()

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    order_id VARCHAR PRIMARY KEY,
                    order_number VARCHAR,
                    customer_id VARCHAR NOT NULL,
                    customer_email VARCHAR,
                    order_date DATE NOT NULL,
                    created_at TIMESTAMP NOT NULL,
                    channel VARCHAR NOT NULL,
                    is_subscription BOOLEAN NOT NULL DEFAULT FALSE,
                    gross_revenue DOUBLE NOT NULL,
                    discounts DOUBLE NOT NULL DEFAULT 0.0,
                    refunds DOUBLE NOT NULL DEFAULT 0.0,
                    shipping_revenue DOUBLE NOT NULL DEFAULT 0.0,
                    net_revenue DOUBLE NOT NULL,
                    data_source VARCHAR NOT NULL DEFAULT 'demo'
                );

                CREATE TABLE IF NOT EXISTS order_items (
                    id VARCHAR PRIMARY KEY,
                    order_id VARCHAR NOT NULL,
                    sku VARCHAR NOT NULL,
                    product_name VARCHAR NOT NULL,
                    quantity INTEGER NOT NULL,
                    unit_price DOUBLE NOT NULL,
                    line_revenue DOUBLE NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sku_costs (
                    sku VARCHAR PRIMARY KEY,
                    product_name VARCHAR NOT NULL,
                    category VARCHAR NOT NULL DEFAULT 'Core',
                    unit_price DOUBLE NOT NULL DEFAULT 0.0,
                    cogs DOUBLE NOT NULL,
                    updated_at TIMESTAMP NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ad_spend (
                    id VARCHAR PRIMARY KEY,
                    spend_date DATE NOT NULL,
                    channel VARCHAR NOT NULL,
                    spend DOUBLE NOT NULL,
                    notes VARCHAR DEFAULT '',
                    data_source VARCHAR NOT NULL DEFAULT 'demo'
                );

                CREATE TABLE IF NOT EXISTS cost_settings (
                    key VARCHAR PRIMARY KEY,
                    value DOUBLE NOT NULL,
                    updated_at TIMESTAMP NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_meta (
                    key VARCHAR PRIMARY KEY,
                    value VARCHAR NOT NULL,
                    updated_at TIMESTAMP NOT NULL
                );
                """
            )
            self._ensure_default_cost_settings()

    def _ensure_default_cost_settings(self) -> None:
        defaults = get_default_cost_settings()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for key, val in defaults.items():
            row = self._conn.execute("SELECT value FROM cost_settings WHERE key = ?", [key]).fetchone()
            if row is None:
                self._conn.execute(
                    "INSERT INTO cost_settings (key, value, updated_at) VALUES (?, ?, ?)",
                    [key, float(val), now],
                )

    def fetchall_dicts(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        with self._lock:
            cursor = self._conn.execute(sql, params or [])
            cols = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
            return [dict(zip(cols, r)) for r in rows]

    def fetchone_dict(self, sql: str, params: list[Any] | None = None) -> dict[str, Any] | None:
        rows = self.fetchall_dicts(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: list[Any] | None = None) -> None:
        with self._lock:
            self._conn.execute(sql, params or [])

    def executemany(self, sql: str, rows: list[tuple[Any, ...]]) -> None:
        if not rows:
            return
        with self._lock:
            self._conn.executemany(sql, rows)

    def bulk_insert(self, table: str, columns: list[str], rows: list[tuple[Any, ...]]) -> None:
        """Fast vectorized bulk insert into DuckDB via pandas DataFrame registration."""
        if not rows:
            return
        df = pd.DataFrame(rows, columns=columns)
        col_list = ", ".join(columns)
        view_name = f"__bulk_{table}"
        with self._lock:
            self._conn.register(view_name, df)
            try:
                self._conn.execute(f"INSERT INTO {table} ({col_list}) SELECT {col_list} FROM {view_name}")
            finally:
                self._conn.unregister(view_name)

    def count_orders(self) -> int:
        row = self.fetchone_dict("SELECT COUNT(*) AS cnt FROM orders")
        return int(row["cnt"]) if row else 0

    def get_meta(self, key: str, default: str = "") -> str:
        row = self.fetchone_dict("SELECT value FROM app_meta WHERE key = ?", [key])
        return str(row["value"]) if row else default

    def set_meta(self, key: str, value: str) -> None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO app_meta (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                [key, value, now],
            )

    def get_cost_settings(self) -> dict[str, float]:
        rows = self.fetchall_dicts("SELECT key, value FROM cost_settings")
        out = dict(get_default_cost_settings())
        for r in rows:
            out[str(r["key"])] = float(r["value"])
        return out

    def update_cost_settings(self, updates: dict[str, float]) -> dict[str, float]:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with self._lock:
            for key, val in updates.items():
                self._conn.execute(
                    """
                    INSERT INTO cost_settings (key, value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                    """,
                    [key, float(val), now],
                )
        return self.get_cost_settings()

    def clear_store_data(self, include_ad_spend: bool = True, include_sku_costs: bool = False) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM order_items")
            self._conn.execute("DELETE FROM orders")
            if include_ad_spend:
                self._conn.execute("DELETE FROM ad_spend")
            if include_sku_costs:
                self._conn.execute("DELETE FROM sku_costs")

    def list_sku_costs(self) -> list[dict[str, Any]]:
        rows = self.fetchall_dicts(
            """
            WITH item_agg AS (
                SELECT
                    sku,
                    MAX(product_name) AS item_name,
                    SUM(quantity) AS units_sold,
                    SUM(line_revenue) AS total_revenue,
                    CASE WHEN SUM(quantity) > 0 THEN SUM(line_revenue) / SUM(quantity) ELSE 0 END AS avg_price
                FROM order_items
                GROUP BY sku
            )
            SELECT
                COALESCE(sc.sku, ia.sku) AS sku,
                COALESCE(sc.product_name, ia.item_name, 'Unnamed Product') AS product_name,
                COALESCE(sc.category, 'Core') AS category,
                ROUND(COALESCE(NULLIF(sc.unit_price, 0), ia.avg_price, 0.0), 2) AS unit_price,
                ROUND(COALESCE(sc.cogs, ROUND(COALESCE(ia.avg_price, 0.0) * (SELECT value FROM cost_settings WHERE key = 'default_cogs_pct'), 2)), 2) AS cogs,
                CASE WHEN sc.sku IS NOT NULL THEN TRUE ELSE FALSE END AS has_custom_cogs,
                COALESCE(ia.units_sold, 0) AS units_sold,
                ROUND(COALESCE(ia.total_revenue, 0.0), 2) AS total_revenue
            FROM sku_costs sc
            FULL OUTER JOIN item_agg ia ON sc.sku = ia.sku
            ORDER BY COALESCE(ia.total_revenue, 0.0) DESC, sku ASC
            """
        )
        for r in rows:
            price = float(r["unit_price"] or 0.0)
            cogs = float(r["cogs"] or 0.0)
            r["gross_margin_pct"] = round(((price - cogs) / price) * 100.0, 1) if price > 0 else 0.0
            r["units_sold"] = int(r["units_sold"] or 0)
        return rows

    def upsert_sku_cost(
        self, sku: str, product_name: str, category: str, unit_price: float, cogs: float
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO sku_costs (sku, product_name, category, unit_price, cogs, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (sku) DO UPDATE SET
                    product_name = excluded.product_name,
                    category = excluded.category,
                    unit_price = excluded.unit_price,
                    cogs = excluded.cogs,
                    updated_at = excluded.updated_at
                """,
                [sku, product_name, category, float(unit_price), float(cogs), now],
            )
        gross_margin_pct = round(((unit_price - cogs) / unit_price) * 100.0, 1) if unit_price > 0 else 0.0
        return {
            "sku": sku,
            "product_name": product_name,
            "category": category,
            "unit_price": round(unit_price, 2),
            "cogs": round(cogs, 2),
            "has_custom_cogs": True,
            "gross_margin_pct": gross_margin_pct,
        }

    def delete_sku_cost(self, sku: str) -> bool:
        with self._lock:
            existing = self._conn.execute("SELECT sku FROM sku_costs WHERE sku = ?", [sku]).fetchone()
            if existing is None:
                return False
            self._conn.execute("DELETE FROM sku_costs WHERE sku = ?", [sku])
            return True

    def list_ad_spend(
        self,
        channel: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        clauses = ["1=1"]
        params: list[Any] = []
        if channel:
            clauses.append("channel = ?")
            params.append(channel)
        if start_date:
            clauses.append("spend_date >= CAST(? AS DATE)")
            params.append(start_date)
        if end_date:
            clauses.append("spend_date <= CAST(? AS DATE)")
            params.append(end_date)
        params.append(limit)
        sql = f"""
            SELECT
                id,
                CAST(spend_date AS VARCHAR) AS spend_date,
                channel,
                ROUND(spend, 2) AS spend,
                COALESCE(notes, '') AS notes,
                data_source
            FROM ad_spend
            WHERE {' AND '.join(clauses)}
            ORDER BY spend_date DESC, channel ASC
            LIMIT ?
        """
        return self.fetchall_dicts(sql, params)

    def create_ad_spend(
        self,
        spend_id: str,
        spend_date: str,
        channel: str,
        spend: float,
        notes: str = "",
        data_source: str = "manual",
    ) -> dict[str, Any]:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO ad_spend (id, spend_date, channel, spend, notes, data_source)
                VALUES (?, CAST(? AS DATE), ?, ?, ?, ?)
                """,
                [spend_id, spend_date, channel, round(float(spend), 2), notes, data_source],
            )
        return {
            "id": spend_id,
            "spend_date": spend_date,
            "channel": channel,
            "spend": round(float(spend), 2),
            "notes": notes,
            "data_source": data_source,
        }

    def update_ad_spend(
        self, spend_id: str, spend_date: str, channel: str, spend: float, notes: str = ""
    ) -> dict[str, Any] | None:
        with self._lock:
            existing = self._conn.execute("SELECT data_source FROM ad_spend WHERE id = ?", [spend_id]).fetchone()
            if existing is None:
                return None
            self._conn.execute(
                """
                UPDATE ad_spend
                SET spend_date = CAST(? AS DATE), channel = ?, spend = ?, notes = ?
                WHERE id = ?
                """,
                [spend_date, channel, round(float(spend), 2), notes, spend_id],
            )
        return {
            "id": spend_id,
            "spend_date": spend_date,
            "channel": channel,
            "spend": round(float(spend), 2),
            "notes": notes,
            "data_source": str(existing[0]),
        }

    def delete_ad_spend(self, spend_id: str) -> bool:
        with self._lock:
            existing = self._conn.execute("SELECT id FROM ad_spend WHERE id = ?", [spend_id]).fetchone()
            if existing is None:
                return False
            self._conn.execute("DELETE FROM ad_spend WHERE id = ?", [spend_id])
            return True
