from pathlib import Path

import pandas as pd

from app.drivee_engine import DriveeEngine


BASE_DIR = Path(__file__).resolve().parent

STATS_PATH = BASE_DIR / "zone_stats.csv"
DISTANCES_PATH = BASE_DIR / "zone_distances.csv"


def load_engine():
    if not STATS_PATH.exists():
        raise FileNotFoundError(f"Файл не найден: {STATS_PATH}")

    if not DISTANCES_PATH.exists():
        raise FileNotFoundError(f"Файл не найден: {DISTANCES_PATH}")

    stats = pd.read_csv(STATS_PATH)
    distances = pd.read_csv(DISTANCES_PATH)

    return DriveeEngine(
        stats=stats,
        distances=distances
    )


engine = load_engine()
