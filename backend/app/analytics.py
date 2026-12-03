from pathlib import Path

import pandas as pd

from app.csv_runtime import BASE_DIR, detect_csv_encoding, load_csv
from app.drivee_engine import DriveeEngine


def load_reference_csv(filename):
    frame = load_csv(filename, optional=True)
    if not frame.empty:
        return frame

    fallback = BASE_DIR / filename
    if not fallback.is_file():
        return frame

    return pd.read_csv(
        fallback,
        encoding=detect_csv_encoding(fallback),
        low_memory=False
    )


def load_engine():
    stats = load_reference_csv("zone_stats.csv")
    distances = load_reference_csv("zone_distances.csv")

    if stats.empty:
        demand = load_reference_csv("zone_demand.csv")
        if not demand.empty and {"zone", "orders"}.issubset(demand.columns):
            demand["orders"] = pd.to_numeric(demand["orders"], errors="coerce").fillna(0)
            group_columns = ["zone"]
            if "slot_start" in demand.columns:
                demand["hour"] = pd.to_datetime(demand["slot_start"], errors="coerce").dt.hour
                group_columns.append("hour")
            aggregations = {"orders": "sum"}
            if "drivers_in_feed" in demand.columns:
                demand["drivers_in_feed"] = pd.to_numeric(
                    demand["drivers_in_feed"], errors="coerce"
                ).fillna(0)
                aggregations["drivers_in_feed"] = "sum"
            stats = demand.groupby(group_columns, dropna=True).agg(aggregations).reset_index()
            if "drivers_in_feed" in stats.columns:
                stats["demand_per_driver"] = (
                    stats["orders"] / stats["drivers_in_feed"].replace(0, float("nan"))
                )
            else:
                stats["demand_per_driver"] = stats["orders"]
            maximum = stats["demand_per_driver"].max()
            stats["score"] = (
                stats["demand_per_driver"] / maximum * 100
                if pd.notna(maximum) and maximum > 0 else 0
            )

    return DriveeEngine(stats=stats, distances=distances)


engine = load_engine()
