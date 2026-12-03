import pandas as pd

from app.simulator import ShiftSimulator


def test_shift_catalog_avoids_scanning_full_feed_when_shifts_file_exists(tmp_path, monkeypatch):
    pd.DataFrame([
        {"shift_id": 7, "driver_id": 12, "shift_start": "2025-01-01 09:00:00",
         "shift_end": "2025-01-01 17:00:00", "rides": 8, "earnings": 4200}
    ]).to_csv(tmp_path / "shifts.csv", index=False)
    pd.DataFrame([
        {"shift_id": 7, "driver_id": 12, "ts": "2025-01-01 09:00:00"}
    ]).to_csv(tmp_path / "feed_snapshots.csv", index=False)

    simulator = ShiftSimulator(data_dir=tmp_path)
    result = simulator.available_shifts()

    assert result[0]["shift_id"] == "7"
    assert result[0]["driver_id"] == "12"
    assert result[0]["start"] == "2025-01-01 09:00:00"
    assert result[0]["end"] == "2025-01-01 17:00:00"
    assert result[0]["snapshots"] is None


def test_historical_bids_ignore_future_rows_and_outcomes(tmp_path):
    pd.DataFrame([
        {"order_id": 1, "driver_id": 2, "shift_id": 3, "bid_ts": "2025-01-01 08:00:00",
         "source": "feed", "bid_price": 400, "outcome": "decline", "accept_ts": None, "done_ts": None},
        {"order_id": 2, "driver_id": 3, "shift_id": 4, "bid_ts": "2025-01-01 08:30:00",
         "source": "feed", "bid_price": 500, "outcome": "done", "accept_ts": "2025-01-01 08:31:00", "done_ts": "2025-01-01 09:00:00"},
        {"order_id": 3, "driver_id": 4, "shift_id": 5, "bid_ts": "2025-01-01 10:01:00",
         "source": "feed", "bid_price": 900, "outcome": "done", "accept_ts": "2025-01-01 10:02:00", "done_ts": "2025-01-01 10:20:00"},
        {"order_id": 4, "driver_id": 5, "shift_id": 6, "bid_ts": "2025-01-01 08:15:00",
         "source": "smartnotif", "bid_price": 700, "outcome": "outbid", "accept_ts": None, "done_ts": None},
    ]).to_csv(tmp_path / "bids.csv", index=False)

    simulator = ShiftSimulator(data_dir=tmp_path)
    history = simulator._load_historical_bids(pd.Timestamp("2025-01-01 10:00:00").to_pydatetime())
    simulator.historical_bids = history
    feed_reference = simulator._historical_bid_reference("feed")
    smart_reference = simulator._historical_bid_reference("smartnotif")

    assert feed_reference == {"median": 450, "count": 2}
    assert smart_reference == {"median": 700, "count": 1}


def test_load_shift_uses_only_pre_shift_bids(tmp_path):
    pd.DataFrame([
        {"shift_id": 1, "driver_id": 7, "ts": "2025-01-01 10:00:00", "driver_zone": 1,
         "radius_m": 2000, "order_ids": "101", "pickup_m": "1000"}
    ]).to_csv(tmp_path / "feed_snapshots.csv", index=False)
    pd.DataFrame([
        {"order_id": 101, "created_ts": "2025-01-01 09:59:00", "from_zone": 1, "to_zone": 2,
         "trip_distance_m": 4000, "trip_duration_s": 600, "passenger_price": 600, "recommended_price": 500}
    ]).to_csv(tmp_path / "orders.csv", index=False)
    pd.DataFrame([
        {"order_id": 10, "driver_id": 2, "shift_id": 2, "bid_ts": "2025-01-01 08:00:00",
         "source": "feed", "bid_price": 400},
        {"order_id": 11, "driver_id": 3, "shift_id": 3, "bid_ts": "2025-01-01 08:30:00",
         "source": "feed", "bid_price": 500},
        {"order_id": 12, "driver_id": 4, "shift_id": 4, "bid_ts": "2025-01-01 10:01:00",
         "source": "feed", "bid_price": 900},
    ]).to_csv(tmp_path / "bids.csv", index=False)

    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("1")
    result = simulator.command("какую ставку предложить?")

    assert simulator.historical_bids["bid_price"].tolist() == [400, 500]
    assert "медиана составила 450 рублей" in result["text"]
