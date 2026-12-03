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


def aggregate_zone_demand(demand):
    if demand.empty or not {"zone", "orders"}.issubset(demand.columns):
        return pd.DataFrame()

    frame = demand.copy()
    frame["orders"] = pd.to_numeric(frame["orders"], errors="coerce")
    group_columns = ["zone"]

    if "slot_start" in frame.columns:
        frame["slot_start"] = pd.to_datetime(frame["slot_start"], errors="coerce")
        group_columns.append("slot_start")
    elif "hour" in frame.columns:
        frame["hour"] = pd.to_numeric(frame["hour"], errors="coerce")
        group_columns.append("hour")

    driver_column = next(
        (name for name in ("drivers_in_feed", "driver_slots") if name in frame.columns),
        None
    )
    aggregations = {"orders": "sum"}
    if driver_column:
        frame[driver_column] = pd.to_numeric(frame[driver_column], errors="coerce")
        aggregations[driver_column] = "sum"

    result = frame.groupby(group_columns, dropna=True).agg(aggregations).reset_index()
    if "slot_start" in result.columns:
        result["hour"] = result["slot_start"].dt.hour
    if driver_column:
        denominator = result[driver_column].where(result[driver_column] > 0)
        result["demand_per_driver"] = (result["orders"] / denominator).fillna(result["orders"])
    else:
        result["demand_per_driver"] = result["orders"]

    values = pd.to_numeric(result["demand_per_driver"], errors="coerce")
    if "slot_start" in result.columns:
        maximum = values.groupby(result["slot_start"]).transform("max")
    elif "hour" in result.columns:
        maximum = values.groupby(result["hour"]).transform("max")
    else:
        maximum = values.max()
    result["score"] = (values / maximum * 100).where(maximum > 0, 0).fillna(0)
    return result


def load_engine():
    demand = load_reference_csv("zone_demand.csv")
    stats = aggregate_zone_demand(demand)
    if stats.empty:
        stats = load_reference_csv("zone_stats.csv")
    distances = load_reference_csv("zone_distances.csv")
    return DriveeEngine(stats=stats, distances=distances)


engine = load_engine()
