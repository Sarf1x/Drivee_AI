from types import SimpleNamespace

import pandas as pd
from fastapi.testclient import TestClient

from app import api
from app.api import routes


def test_csv_upload_requires_configured_token(monkeypatch, tmp_path):
    monkeypatch.setenv("DRIVEE_UPLOAD_TOKEN", "test-upload-token")
    monkeypatch.setattr(routes, "get_data_dir", lambda: tmp_path)
    client = TestClient(api.app)

    response = client.post(
        "/api/dataset/upload",
        files=[("files", ("feed_snapshots.csv", "shift_id,driver_id,ts\\n1,2,2026-12-01 10:00:00\\n", "text/csv"))],
    )

    assert response.status_code == 401
    assert not (tmp_path / "feed_snapshots.csv").exists()


def test_invalid_csv_upload_does_not_replace_active_dataset(monkeypatch, tmp_path):
    monkeypatch.setenv("DRIVEE_UPLOAD_TOKEN", "test-upload-token")
    monkeypatch.setattr(routes, "get_data_dir", lambda: tmp_path)
    (tmp_path / "feed_snapshots.csv").write_text(
        "shift_id,driver_id,ts\\nold,2,2026-12-01 10:00:00\\n", encoding="utf-8"
    )
    (tmp_path / "orders.csv").write_text("order_id\\nold-order\\n", encoding="utf-8")
    client = TestClient(api.app)

    response = client.post(
        "/api/dataset/upload",
        headers={"X-Upload-Token": "test-upload-token"},
        files=[
            ("files", ("feed_snapshots.csv", "shift_id,ts\\n1,2026-12-01 10:00:00\\n", "text/csv")),
            ("files", ("orders.csv", "order_id\\nnew-order\\n", "text/csv")),
        ],
    )

    assert response.status_code == 422
    assert "old" in (tmp_path / "feed_snapshots.csv").read_text(encoding="utf-8")
    assert "old-order" in (tmp_path / "orders.csv").read_text(encoding="utf-8")


def test_valid_csv_upload_replaces_dataset_and_refreshes_runtime(monkeypatch, tmp_path):
    monkeypatch.setenv("DRIVEE_UPLOAD_TOKEN", "test-upload-token")
    monkeypatch.setattr(routes, "get_data_dir", lambda: tmp_path)
    monkeypatch.setattr(
        routes,
        "load_engine",
        lambda: SimpleNamespace(stats=pd.DataFrame({"zone": [7]}), distances=pd.DataFrame()),
    )
    cache_dir = tmp_path / ".drivee_cache"
    cache_dir.mkdir()
    (cache_dir / "stale.csv").write_text("stale", encoding="utf-8")
    client = TestClient(api.app)

    response = client.post(
        "/api/dataset/upload",
        headers={"X-Upload-Token": "test-upload-token"},
        files=[
            ("files", ("feed_snapshots.csv", "shift_id,driver_id,ts\\nnew,2,2026-12-01 10:00:00\\n", "text/csv")),
            ("files", ("orders.csv", "order_id\\nnew-order\\n", "text/csv")),
        ],
    )

    assert response.status_code == 200
    assert response.json()["uploaded"] == ["feed_snapshots.csv", "orders.csv"]
    assert "new" in (tmp_path / "feed_snapshots.csv").read_text(encoding="utf-8")
    assert not cache_dir.exists()
    assert routes.engine.stats["zone"].tolist() == [7]
    assert routes.simulator.data_dir == tmp_path
