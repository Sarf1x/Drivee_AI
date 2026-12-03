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



def test_aggregate_zone_demand_uses_order_and_driver_counts():
    demand = pd.DataFrame([
        {"zone": 1, "hour": 10, "orders": 30, "drivers_in_feed": 10},
        {"zone": 1, "hour": 10, "orders": 20, "drivers_in_feed": 10},
        {"zone": 2, "hour": 10, "orders": 10, "drivers_in_feed": 10},
        {"zone": 1, "hour": 11, "orders": 50, "drivers_in_feed": 10},
    ])

    stats = analytics.aggregate_zone_demand(demand)

    zone_one = stats[(stats["zone"] == 1) & (stats["hour"] == 10)].iloc[0]
    assert zone_one["orders"] == 50
    assert zone_one["demand_per_driver"] == 2.5
    assert zone_one["score"] == 100



def test_zone_demand_keeps_quarter_hour_intervals():
    demand = pd.DataFrame([
        {"zone": 1, "slot_start": "2025-01-01 10:00:00", "orders": 20, "drivers_in_feed": 10},
        {"zone": 2, "slot_start": "2025-01-01 10:00:00", "orders": 10, "drivers_in_feed": 10},
        {"zone": 1, "slot_start": "2025-01-01 10:15:00", "orders": 5, "drivers_in_feed": 10},
        {"zone": 2, "slot_start": "2025-01-01 10:15:00", "orders": 30, "drivers_in_feed": 10},
    ])

    stats = analytics.aggregate_zone_demand(demand)

    assert len(stats) == 4
    first_slot = stats[stats["slot_start"] == pd.Timestamp("2025-01-01 10:00:00")]
    assert first_slot.loc[first_slot["zone"] == 1, "score"].iloc[0] == 100
