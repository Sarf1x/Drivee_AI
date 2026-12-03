import pandas as pd

import app.analytics as analytics


def test_reference_csv_uses_packaged_fallback_when_final_folder_has_no_reference(tmp_path, monkeypatch):
    pd.DataFrame([
        {"zone": 1, "hour": 12, "score": 90},
        {"zone": 2, "hour": 12, "score": 70}
    ]).to_csv(tmp_path / "zone_stats.csv", index=False)

    monkeypatch.setattr(analytics, "BASE_DIR", tmp_path)
    monkeypatch.setattr(analytics, "load_csv", lambda filename, optional=False: pd.DataFrame())

    stats = analytics.load_reference_csv("zone_stats.csv")

    assert stats["zone"].tolist() == [1, 2]
    assert stats["score"].tolist() == [90, 70]


def test_final_folder_reference_data_has_priority_over_packaged_fallback(tmp_path, monkeypatch):
    packaged = tmp_path / "zone_stats.csv"
    pd.DataFrame([{"zone": 99, "hour": 12, "score": 1}]).to_csv(packaged, index=False)

    supplied = pd.DataFrame([{"zone": 3, "hour": 12, "score": 80}])
    monkeypatch.setattr(analytics, "BASE_DIR", tmp_path)
    monkeypatch.setattr(analytics, "load_csv", lambda filename, optional=False: supplied.copy())

    stats = analytics.load_reference_csv("zone_stats.csv")

    assert stats["zone"].tolist() == [3]
