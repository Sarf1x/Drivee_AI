from pathlib import Path
import os

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent


def get_data_dir():
    configured = os.getenv("DRIVEE_DATA_DIR")
    if configured:
        path = Path(configured).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"Каталог данных не найден: {path}")
        return path
    return BASE_DIR


def load_csv(filename, required_columns):
    path = get_data_dir() / filename
    if not path.is_file():
        raise FileNotFoundError(f"Файл данных не найден: {path}")

    frame = pd.read_csv(path, low_memory=False)
    missing = sorted(set(required_columns) - set(frame.columns))
    if missing:
        raise ValueError(
            f"В файле {filename} отсутствуют обязательные столбцы: {', '.join(missing)}"
        )
    if frame.empty:
        raise ValueError(f"Файл данных пуст: {filename}")

    return frame
