"""Pytest fixtures isolating DuckDB and .env state per test module."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, main
from app.db import Database
from app.seed import DEMO_SEED, seed_demo_database


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_ltv.duckdb"
    env_file = tmp_path / ".env"
    env_file.write_text("PORT=8111\nBRAND_NAME=Test Brand\n", encoding="utf-8")

    monkeypatch.setenv("DUCKDB_PATH", str(db_file))
    monkeypatch.delenv("SHOPIFY_STORE_DOMAIN", raising=False)
    monkeypatch.delenv("SHOP_DOMAIN", raising=False)
    monkeypatch.delenv("SHOPIFY_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("BRAND_NAME", raising=False)
    monkeypatch.setattr(config, "ENV_PATH", env_file)

    Database.close_all()
    db = Database.get_instance(db_file)
    seed_demo_database(db, seed=DEMO_SEED)

    yield {"db": db, "db_file": db_file, "env_file": env_file}

    Database.close_all()


@pytest.fixture()
def client(isolated_env):
    with TestClient(main.app) as c:
        yield c
