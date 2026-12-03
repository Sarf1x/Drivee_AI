from app.drivee_engine import DriveeEngine
import pandas as pd


def test_zone_recommendation_uses_latest_completed_quarter_hour():
    stats = pd.DataFrame([
        {"zone": 1, "hour": 10, "slot_start": "2025-01-01 10:00:00", "orders": 20, "demand_per_driver": 2, "score": 100},
        {"zone": 2, "hour": 10, "slot_start": "2025-01-01 10:00:00", "orders": 10, "demand_per_driver": 1, "score": 50},
        {"zone": 1, "hour": 10, "slot_start": "2025-01-01 10:15:00", "orders": 5, "demand_per_driver": 0.5, "score": 50},
        {"zone": 2, "hour": 10, "slot_start": "2025-01-01 10:15:00", "orders": 30, "demand_per_driver": 3, "score": 100},
    ])
    distances = pd.DataFrame([{"zone_a": 1, "zone_b": 2, "distance_km": 1.5}])
    engine = DriveeEngine(stats=stats, distances=distances)

    result = engine.get_zone_recommendations(
        current_zone=1,
        hour=10,
        top_n=1,
        current_ts=pd.Timestamp("2025-01-01 10:20:00")
    )

    assert result.iloc[0]["zone"] == 2
    assert result.iloc[0]["score"] == 50
