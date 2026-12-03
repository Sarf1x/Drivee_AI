from pathlib import Path

import pandas as pd

from app.prepare_cache import build_feed_cache
from app.simulator import ShiftSimulator


def test_prepare_cache_indexes_all_shift_rows_in_single_pass(tmp_path):
    pd.DataFrame([
        {"shift_id": 10, "driver_id": 20, "ts": "2026-12-01 10:00:00",
         "driver_zone": 1, "radius_m": 5000, "order_ids": "100", "pickup_m": "500"},
        {"shift_id": 11, "driver_id": 21, "ts": "2026-12-01 11:00:00",
         "driver_zone": 2, "radius_m": 3000, "order_ids": "101", "pickup_m": "700"},
    ]).to_csv(tmp_path / "feed_snapshots.csv", index=False)
    pd.DataFrame([
        {"shift_id": 10, "driver_id": 20, "shift_start": "2026-12-01 10:00:00",
         "shift_end": "2026-12-01 10:10:00"},
        {"shift_id": 11, "driver_id": 21, "shift_start": "2026-12-01 11:00:00",
         "shift_end": "2026-12-01 11:10:00"},
    ]).to_csv(tmp_path / "shifts.csv", index=False)

    result = build_feed_cache(tmp_path, chunksize=1)

    assert result == {"shifts": 2, "cached_shifts": 2, "rows": 2}
    simulator = ShiftSimulator(data_dir=tmp_path)
    assert simulator._read_frame_cache(
        simulator._cache_path(
            "feed",
            ("10", (tmp_path / "feed_snapshots.csv").stat().st_size,
             (tmp_path / "feed_snapshots.csv").stat().st_mtime_ns,
             tuple(sorted(["driver_id", "driver_zone", "order_ids", "pickup_m", "radius_m", "shift_id", "ts"])))
        )
    ) is not None
