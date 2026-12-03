from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pandas as pd

from app.csv_runtime import detect_csv_encoding, get_data_dir


DATASET_FILES = {
    "shifts.csv": {
        "description": "Справочник смен",
        "required_columns": set(),
        "required_for_simulator": False
    },
    "feed_snapshots.csv": {
        "description": "Снимки ленты заказов",
        "required_columns": {"shift_id", "driver_id", "ts"},
        "required_for_simulator": True
    },
    "smart_notifications.csv": {
        "description": "Умные уведомления",
        "required_columns": {"shift_id", "order_id", "sent_ts"},
        "required_for_simulator": False
    },
    "orders.csv": {
        "description": "Данные заказов",
        "required_columns": {"order_id"},
        "required_for_simulator": True
    },
    "bids.csv": {
        "description": "Ставки и результаты торгов",
        "required_columns": set(),
        "required_for_simulator": False
    },
    "zone_demand.csv": {
        "description": "Спрос по зонам",
        "required_columns": set(),
        "required_for_simulator": False
    },
    "zone_distances.csv": {
        "description": "Расстояния между зонами",
        "required_columns": set(),
        "required_for_simulator": False
    }
}


class DatasetLoader:
    def __init__(self, data_dir: str | Path | None = None, chunksize: int = 100_000):
        self.data_dir = Path(data_dir).expanduser().resolve() if data_dir else get_data_dir()
        self.chunksize = max(1, int(chunksize))

    def _resolve(self, filename: str) -> Path:
        if filename not in DATASET_FILES:
            raise ValueError(f"Неизвестный CSV-файл: {filename}")
        return self.data_dir / filename

    def inspect_file(self, filename: str) -> dict:
        specification = DATASET_FILES[filename]
        path = self._resolve(filename)
        result = {
            "file": filename,
            "description": specification["description"],
            "exists": path.is_file(),
            "required_for_simulator": specification["required_for_simulator"],
            "size_bytes": path.stat().st_size if path.is_file() else None,
            "encoding": None,
            "columns": [],
            "missing_required_columns": [],
            "status": "missing"
        }
        if not path.is_file():
            return result

        try:
            encoding = detect_csv_encoding(path)
            columns = list(pd.read_csv(path, encoding=encoding, nrows=0).columns)
        except (OSError, UnicodeError, pd.errors.ParserError, ValueError) as error:
            result["status"] = "invalid"
            result["error"] = str(error)
            return result

        missing = sorted(specification["required_columns"] - set(columns))
        result.update({
            "encoding": encoding,
            "columns": columns,
            "missing_required_columns": missing,
            "status": "invalid" if missing else "ready"
        })
        return result

    def diagnostics(self) -> dict:
        files = [self.inspect_file(filename) for filename in DATASET_FILES]
        required_files = [item for item in files if item["required_for_simulator"]]
        ready = all(item["status"] == "ready" for item in required_files)
        return {
            "data_dir": str(self.data_dir),
            "ready_for_simulator": ready,
            "files": files,
            "missing_files": [item["file"] for item in files if not item["exists"]],
            "invalid_files": [item["file"] for item in files if item["status"] == "invalid"]
        }

    def iter_chunks(
        self,
        filename: str,
        usecols: list[str] | None = None,
        chunksize: int | None = None
    ) -> Iterator[pd.DataFrame]:
        path = self._resolve(filename)
        if not path.is_file():
            raise FileNotFoundError(f"Файл не найден: {path}")

        encoding = detect_csv_encoding(path)
        yield from pd.read_csv(
            path,
            encoding=encoding,
            low_memory=False,
            usecols=usecols,
            chunksize=max(1, int(chunksize or self.chunksize))
        )

    def load_small_file(
        self,
        filename: str,
        usecols: list[str] | None = None,
        nrows: int | None = None
    ) -> pd.DataFrame:
        path = self._resolve(filename)
        if not path.is_file():
            raise FileNotFoundError(f"Файл не найден: {path}")

        encoding = detect_csv_encoding(path)
        return pd.read_csv(
            path,
            encoding=encoding,
            low_memory=False,
            usecols=usecols,
            nrows=nrows
        )
