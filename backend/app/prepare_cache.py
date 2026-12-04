from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from app.csv_runtime import detect_csv_encoding
from app.simulator import ShiftSimulator


def build_feed_cache(data_dir: str | Path | None = None, chunksize: int = 100_000) -> dict[str, int]:
    """Build per-shift feed caches in one sequential pass over feed_snapshots.csv."""
    simulator = ShiftSimulator(data_dir=Path(data_dir) if data_dir else None)
    if not (simulator.data_dir / "shifts.csv").is_file():
        raise FileNotFoundError(
            "Для быстрой индексации нужен shifts.csv. Поместите его рядом с остальными CSV."
        )

    feed_path = simulator._path("feed_snapshots.csv")
    stat = feed_path.stat()
    header = pd.read_csv(feed_path, encoding=detect_csv_encoding(feed_path), nrows=0)
    required = {"shift_id", "driver_id", "ts"}
    optional = {"driver_zone", "radius_m", "order_ids", "pickup_m"}
    missing = required - set(header.columns)
    if missing:
        raise ValueError("feed_snapshots.csv: отсутствуют столбцы " + ", ".join(sorted(missing)))
    usecols = sorted(required | (optional & set(header.columns)))

    shifts = simulator.available_shifts()
    shift_ids = {simulator._normalize_id(item["shift_id"]) for item in shifts}
    cache_paths = {
        shift_id: simulator._cache_path(
            "feed", (shift_id, stat.st_size, stat.st_mtime_ns, tuple(usecols))
        )
        for shift_id in shift_ids
    }
    cache_paths = {key: value for key, value in cache_paths.items() if value is not None}
    temporary_paths = {
        key: path.with_suffix(path.suffix + ".building")
        for key, path in cache_paths.items()
    }
    for path in temporary_paths.values():
        path.unlink(missing_ok=True)

    row_counts = {shift_id: 0 for shift_id in cache_paths}
    for chunk in simulator._chunks(feed_path, chunksize=max(1, int(chunksize)), usecols=usecols):
        chunk["_cache_shift_id"] = chunk["shift_id"].map(simulator._normalize_id)
        for shift_id, part in chunk.groupby("_cache_shift_id", sort=False):
            if shift_id not in temporary_paths:
                continue
            output = temporary_paths[shift_id]
            part.drop(columns=["_cache_shift_id"]).to_csv(
                output,
                mode="a",
                header=not output.exists(),
                index=False,
            )
            row_counts[shift_id] += len(part)

    for shift_id, temporary in temporary_paths.items():
        if temporary.is_file():
            os.replace(temporary, cache_paths[shift_id])

    return {
        "shifts": len(cache_paths),
        "cached_shifts": sum(count > 0 for count in row_counts.values()),
        "rows": sum(row_counts.values()),
    }


if __name__ == "__main__":
    result = build_feed_cache()
    print(
        "Кэш ленты подготовлен: "
        f"{result['cached_shifts']}/{result['shifts']} смен, "
        f"{result['rows']:,} строк."
    )
