import pandas as pd
import pytest

from app.drivee_engine import DriveeEngine


def test_score_order_returns_metrics():
    engine = DriveeEngine()
    result = engine.score_order(450, 6000, 900, 1000, 180)
    assert 0 <= result["drivee_score"] <= 100
    assert result["total_distance_km"] == 7.0
    assert result["total_time_min"] == 18.0


def test_score_order_rejects_negative_values():
    engine = DriveeEngine()
    with pytest.raises(ValueError):
        engine.score_order(450, -1, 900, 1000, 180)


def test_zone_recommendations_work_without_distances():
    stats = pd.DataFrame({
        "zone": [1, 2, 3],
        "hour": [12, 12, 12],
        "orders": [100, 200, 150]
    })
    engine = DriveeEngine(stats=stats)
    result = engine.get_zone_recommendations(1, 12, 2)
    assert result["zone"].tolist() == [2, 3]


def test_zone_recommendations_accept_missing_hour_column():
    stats = pd.DataFrame({
        "zone": [1, 2],
        "demand_per_driver": [1.0, 2.0]
    })
    engine = DriveeEngine(stats=stats)
    result = engine.get_zone_recommendations(1, 8)
    assert result.iloc[0]["zone"] == 2


def test_empty_data_returns_empty_recommendations():
    engine = DriveeEngine()
    result = engine.get_zone_recommendations(1, 8)
    assert result.empty
