from __future__ import annotations

import csv
import hashlib
import os
import re
import threading
import time
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd

from app.csv_runtime import detect_csv_encoding, get_data_dir
from app.analytics import engine


NUMBER_WORDS = {
    "один": 1, "одна": 1, "одно": 1, "одного": 1, "одну": 1,
    "два": 2, "две": 2, "двух": 2,
    "три": 3, "трех": 3, "трёх": 3,
    "четыре": 4, "четырех": 4, "четырёх": 4,
    "пять": 5, "пяти": 5,
    "шесть": 6, "шести": 6,
    "семь": 7, "семи": 7,
    "восемь": 8, "восьми": 8,
    "девять": 9, "девяти": 9,
    "десять": 10, "десяти": 10,
    "сто": 100, "двести": 200, "двухсот": 200, "триста": 300, "трехсот": 300, "трёхсот": 300,
    "четыреста": 400, "четырехсот": 400, "четырёхсот": 400,
    "пятьсот": 500, "пятисот": 500, "шестьсот": 600, "шестисот": 600,
    "семьсот": 700, "семисот": 700, "восемьсот": 800, "восьмисот": 800,
    "девятьсот": 900, "девятисот": 900
}


def extract_number_after(text: str, markers: tuple[str, ...]) -> float | None:
    for marker in markers:
        position = text.find(marker)
        if position < 0:
            continue
        tail = text[position + len(marker):]
        match = re.search(r"(\d+(?:[.,]\d+)?)", tail)
        if match:
            return float(match.group(1).replace(",", "."))
        for word, value in NUMBER_WORDS.items():
            if re.search(rf"\b{word}\b", tail):
                return float(value)
    return None


class ShiftSimulator:
    def __init__(self, data_dir: Path | None = None, log_path: Path | None = None):
        self.data_dir = data_dir or get_data_dir()
        self.log_path = log_path or self.data_dir / "log.csv"
        self.lock = threading.RLock()
        self.frames: dict[str, pd.DataFrame] = {}
        self.orders: dict[str, dict[str, Any]] = {}
        self.shift_id: str | None = None
        self.driver_id: str | None = None
        self.clock: datetime | None = None
        self.start_clock: datetime | None = None
        self.end_clock: datetime | None = None
        self.preferences = {"min_price": None, "max_pickup_km": None, "exclude_to_zone": None}
        self.logs: list[dict[str, Any]] = []
        self.announced_orders: set[str] = set()
        self.recommended_orders: set[str] = set()
        self.accepted_order_ids: set[str] = set()
        self.skipped_order_ids: set[str] = set()
        self._available_shifts_cache_key: tuple[int, ...] | None = None
        self._available_shifts_cache: list[dict[str, Any]] | None = None
        self.historical_bids = pd.DataFrame(columns=["bid_ts", "bid_price", "source"])

    def _cache_path(self, kind: str, fingerprint: Any) -> Path | None:
        cache_dir = Path(os.getenv("DRIVEE_CACHE_DIR", str(self.data_dir / ".drivee_cache"))).expanduser()
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        digest = hashlib.sha256(repr(fingerprint).encode("utf-8")).hexdigest()[:20]
        return cache_dir / f"{kind}_{digest}.csv"

    @staticmethod
    def _read_frame_cache(path: Path | None) -> pd.DataFrame | None:
        if path is None or not path.is_file():
            return None
        try:
            return pd.read_csv(path, low_memory=False)
        except (OSError, UnicodeError, ValueError, pd.errors.ParserError):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            return None

    @staticmethod
    def _write_frame_cache(path: Path | None, frame: pd.DataFrame) -> None:
        if path is None:
            return
        temporary = path.with_suffix(path.suffix + ".tmp")
        try:
            frame.to_csv(temporary, index=False)
            os.replace(temporary, path)
        except OSError:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


    @staticmethod
    def _normalize_id(value: Any) -> str:
        if value is None or pd.isna(value):
            return ""
        text = str(value).strip()
        try:
            number = float(text)
            if number.is_integer():
                return str(int(number))
        except (TypeError, ValueError):
            pass
        return text

    @staticmethod
    def _chunks(path: Path, chunksize: int = 100_000, usecols: list[str] | None = None):
        encoding = detect_csv_encoding(path)
        yield from pd.read_csv(
            path,
            encoding=encoding,
            low_memory=False,
            chunksize=chunksize,
            usecols=usecols
        )

    def _path(self, name: str) -> Path:
        path = self.data_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"Не найден обязательный файл: {name}")
        return path

    @staticmethod
    def _validate_columns(frame: pd.DataFrame, name: str, required: set[str]):
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"{name}: отсутствуют столбцы {', '.join(sorted(missing))}")

    def diagnostics(self) -> dict[str, Any]:
        specifications = {
            "feed_snapshots.csv": {
                "required": {"shift_id", "driver_id", "ts"},
                "useful": {"driver_zone", "radius_m", "order_ids", "pickup_m"},
                "optional_file": False
            },
            "orders.csv": {
                "required": {"order_id"},
                "useful": {"created_ts", "from_zone", "to_zone", "passenger_price", "trip_distance_m", "trip_duration_s", "recommended_price"},
                "optional_file": False
            },
            "smart_notifications.csv": {
                "required": {"shift_id", "order_id", "sent_ts"},
                "useful": {"driver_id", "driver_zone", "price", "pickup_m", "wave"},
                "optional_file": True
            }
        }
        checks = []
        errors = []
        warnings = []
        columns_by_file: dict[str, set[str]] = {}

        for filename, specification in specifications.items():
            path = self.data_dir / filename
            optional_file = specification["optional_file"]
            if not path.is_file():
                status = "warning" if optional_file else "error"
                message = "Файл необязателен и не найден" if optional_file else "Обязательный файл не найден"
                entry = {"file": filename, "status": status, "message": message, "missing": []}
                checks.append(entry)
                (warnings if optional_file else errors).append(f"{filename}: {message}")
                continue

            try:
                encoding = detect_csv_encoding(path)
                columns = set(pd.read_csv(path, encoding=encoding, nrows=0).columns)
            except Exception as error:
                message = f"Не удалось прочитать заголовок: {error}"
                checks.append({"file": filename, "status": "error", "message": message, "missing": []})
                errors.append(f"{filename}: {message}")
                continue

            columns_by_file[filename] = columns
            missing_required = sorted(specification["required"] - columns)
            missing_useful = sorted(specification["useful"] - columns)
            if missing_required:
                status = "warning" if optional_file else "error"
                message = "Отсутствуют обязательные для файла поля: " + ", ".join(missing_required)
                (warnings if optional_file else errors).append(f"{filename}: {message}")
            elif missing_useful:
                status = "warning"
                message = "Не хватает необязательных полей: " + ", ".join(missing_useful)
                warnings.append(f"{filename}: {message}")
            else:
                status = "success"
                message = "Структура распознана"
            checks.append({
                "file": filename,
                "status": status,
                "message": message,
                "missing": missing_required + missing_useful
            })

        feed_columns = columns_by_file.get("feed_snapshots.csv", set())
        order_columns = columns_by_file.get("orders.csv", set())
        recommendation_fields = {"order_ids", "pickup_m"}.issubset(feed_columns) and {
            "passenger_price", "trip_distance_m", "trip_duration_s"
        }.issubset(order_columns)
        if not recommendation_fields:
            warnings.append("Для оценки заказов не хватает полей ленты или параметров поездки в orders.csv")

        return {
            "ready": not errors,
            "recommendations_ready": recommendation_fields,
            "data_dir": str(self.data_dir),
            "checks": checks,
            "errors": errors,
            "warnings": warnings
        }

    def available_shifts(self) -> list[dict[str, Any]]:
        feed_path = self._path("feed_snapshots.csv")
        feed_stat = feed_path.stat()
        shifts_path = self.data_dir / "shifts.csv"
        shifts_stat = shifts_path.stat() if shifts_path.is_file() else None
        cache_key = (
            feed_stat.st_size,
            feed_stat.st_mtime_ns,
            shifts_stat.st_size if shifts_stat else 0,
            shifts_stat.st_mtime_ns if shifts_stat else 0
        )
        if self._available_shifts_cache_key == cache_key and self._available_shifts_cache is not None:
            return [item.copy() for item in self._available_shifts_cache]

        if shifts_stat is not None:
            try:
                encoding = detect_csv_encoding(shifts_path)
                columns = set(pd.read_csv(shifts_path, encoding=encoding, nrows=0).columns)
                required = {"shift_id", "driver_id", "shift_start", "shift_end"}
                if required.issubset(columns):
                    shifts = pd.read_csv(
                        shifts_path,
                        encoding=encoding,
                        usecols=sorted(required),
                        low_memory=False
                    )
                    shifts["shift_start"] = pd.to_datetime(shifts["shift_start"], errors="coerce")
                    shifts["shift_end"] = pd.to_datetime(shifts["shift_end"], errors="coerce")
                    shifts = shifts.dropna(subset=["shift_id", "driver_id", "shift_start", "shift_end"])
                    result = []
                    for row in shifts.to_dict("records"):
                        shift_id = self._normalize_id(row["shift_id"])
                        driver_id = self._normalize_id(row["driver_id"])
                        if not shift_id or not driver_id:
                            continue
                        result.append({
                            "shift_id": shift_id,
                            "driver_id": driver_id,
                            "start": row["shift_start"].strftime("%Y-%m-%d %H:%M:%S"),
                            "end": row["shift_end"].strftime("%Y-%m-%d %H:%M:%S"),
                            "snapshots": None
                        })
                    if result:
                        result.sort(key=lambda item: (item["start"], item["shift_id"], item["driver_id"]))
                        self._available_shifts_cache_key = cache_key
                        self._available_shifts_cache = [item.copy() for item in result]
                        return result
            except (OSError, UnicodeError, ValueError, pd.errors.ParserError):
                pass

        required = {"shift_id", "driver_id", "ts"}
        totals: dict[tuple[str, str], dict[str, Any]] = {}
        for chunk in self._chunks(feed_path, usecols=["shift_id", "driver_id", "ts"]):
            self._validate_columns(chunk, feed_path.name, required)
            frame = chunk.dropna(subset=["ts", "shift_id", "driver_id"]).copy()
            frame["ts"] = pd.to_datetime(frame["ts"], errors="coerce")
            frame = frame.dropna(subset=["ts"])
            frame["_shift"] = frame["shift_id"].map(self._normalize_id)
            frame["_driver"] = frame["driver_id"].map(self._normalize_id)
            frame = frame[(frame["_shift"] != "") & (frame["_driver"] != "")]
            grouped = frame.groupby(["_shift", "_driver"], sort=False)["ts"].agg(["min", "max", "count"])
            for (shift_id, driver_id), row in grouped.iterrows():
                key = (shift_id, driver_id)
                current = totals.get(key)
                if current is None:
                    totals[key] = {"start": row["min"], "end": row["max"], "snapshots": int(row["count"])}
                else:
                    current["start"] = min(current["start"], row["min"])
                    current["end"] = max(current["end"], row["max"])
                    current["snapshots"] += int(row["count"])
        result = [{
            "shift_id": shift_id,
            "driver_id": driver_id,
            "start": values["start"].strftime("%Y-%m-%d %H:%M:%S"),
            "end": values["end"].strftime("%Y-%m-%d %H:%M:%S"),
            "snapshots": values["snapshots"]
        } for (shift_id, driver_id), values in totals.items()]
        result = sorted(result, key=lambda item: (item["start"], item["shift_id"], item["driver_id"]))
        self._available_shifts_cache_key = cache_key
        self._available_shifts_cache = [item.copy() for item in result]
        return result

    def load_shift(self, shift_id: str, start_ts: str | None = None) -> dict[str, Any]:
        with self.lock:
            feed_path = self._path("feed_snapshots.csv")
            smart_path = self.data_dir / "smart_notifications.csv"
            orders_path = self._path("orders.csv")
            feed_required = {"shift_id", "driver_id", "ts"}
            feed_optional = {"driver_zone", "radius_m", "order_ids", "pickup_m"}
            smart_required = {"shift_id", "order_id", "sent_ts"}
            smart_optional = {"driver_id", "driver_zone", "price", "pickup_m", "wave"}
            feed_columns = set(pd.read_csv(
                feed_path, encoding=detect_csv_encoding(feed_path), nrows=0
            ).columns)
            missing_feed = feed_required - feed_columns
            if missing_feed:
                raise ValueError(
                    f"{feed_path.name}: отсутствуют столбцы {', '.join(sorted(missing_feed))}"
                )
            feed_usecols = sorted(feed_required | (feed_optional & feed_columns))
            feed_stat = feed_path.stat()
            feed_cache = self._cache_path(
                "feed",
                (self._normalize_id(shift_id), feed_stat.st_size, feed_stat.st_mtime_ns, tuple(feed_usecols))
            )
            feed = self._read_frame_cache(feed_cache)
            if feed is None:
                feed_parts = []
                for chunk in self._chunks(feed_path, usecols=feed_usecols):
                    self._validate_columns(chunk, feed_path.name, feed_required)
                    for column in feed_optional:
                        if column not in chunk.columns:
                            chunk[column] = pd.NA
                    part = chunk[chunk["shift_id"].map(self._normalize_id) == self._normalize_id(shift_id)]
                    if not part.empty:
                        feed_parts.append(part)
                if not feed_parts:
                    raise ValueError(f"Смена {shift_id} не найдена в снимках ленты")
                feed = pd.concat(feed_parts, ignore_index=True)
                self._write_frame_cache(feed_cache, feed)

            smart = pd.DataFrame(columns=sorted(smart_required | smart_optional))
            if smart_path.is_file():
                smart_stat = smart_path.stat()
                smart_encoding = detect_csv_encoding(smart_path)
                smart_columns = set(pd.read_csv(smart_path, encoding=smart_encoding, nrows=0).columns)
                if smart_required.issubset(smart_columns):
                    smart_usecols = sorted(smart_required | (smart_optional & smart_columns))
                    smart_cache = self._cache_path(
                        "smart",
                        (self._normalize_id(shift_id), smart_stat.st_size, smart_stat.st_mtime_ns, tuple(smart_usecols))
                    )
                    smart = self._read_frame_cache(smart_cache)
                    if smart is None:
                        smart_parts = []
                        for chunk in self._chunks(smart_path, usecols=smart_usecols):
                            for column in smart_optional:
                                if column not in chunk.columns:
                                    chunk[column] = pd.NA
                            part = chunk[chunk["shift_id"].map(self._normalize_id) == self._normalize_id(shift_id)]
                            if not part.empty:
                                smart_parts.append(part)
                        smart = pd.concat(smart_parts, ignore_index=True) if smart_parts else pd.DataFrame(columns=smart_usecols)
                        self._write_frame_cache(smart_cache, smart)
            feed["ts"] = pd.to_datetime(feed["ts"], errors="coerce")
            if not smart.empty:
                smart["sent_ts"] = pd.to_datetime(smart["sent_ts"], errors="coerce")
            feed = feed.dropna(subset=["ts"]).sort_values("ts", kind="stable").reset_index(drop=True)
            if start_ts:
                requested = pd.to_datetime(start_ts, errors="coerce")
                if pd.isna(requested):
                    raise ValueError("Некорректный формат start_ts")
                feed = feed[feed["ts"] >= requested].reset_index(drop=True)
                if not smart.empty:
                    smart = smart[smart["sent_ts"] >= requested].reset_index(drop=True)
            if feed.empty:
                raise ValueError("Для выбранного времени нет снимков смены")
            driver_ids = {
                value for value in feed["driver_id"].map(self._normalize_id).tolist() if value
            }
            if len(driver_ids) != 1:
                raise ValueError("В выбранной смене найдено несколько водителей")
            selected_driver_id = next(iter(driver_ids))
            if not smart.empty:
                if "driver_id" in smart.columns:
                    smart_driver_ids = smart["driver_id"].map(self._normalize_id)
                    smart = smart[(smart_driver_ids == "") | (smart_driver_ids == selected_driver_id)]
                smart = smart.dropna(subset=["sent_ts"]).sort_values("sent_ts", kind="stable").reset_index(drop=True)
            order_ids = set()
            for value in feed["order_ids"].dropna().astype(str):
                order_ids.update(self._normalize_id(item) for item in value.split(";") if self._normalize_id(item))
            if not smart.empty:
                order_ids.update(smart["order_id"].dropna().map(self._normalize_id))
            order_required = {"order_id"}
            order_optional = {"created_ts", "from_zone", "to_zone", "trip_distance_m", "trip_duration_s", "passenger_price", "recommended_price"}
            order_columns = set(pd.read_csv(
                orders_path, encoding=detect_csv_encoding(orders_path), nrows=0
            ).columns)
            missing_order = order_required - order_columns
            if missing_order:
                raise ValueError(
                    f"{orders_path.name}: отсутствуют столбцы {', '.join(sorted(missing_order))}"
                )
            order_usecols = sorted(order_required | (order_optional & order_columns))
            orders_stat = orders_path.stat()
            orders_cache = self._cache_path(
                "orders",
                (self._normalize_id(shift_id), orders_stat.st_size, orders_stat.st_mtime_ns, tuple(sorted(order_ids)), tuple(order_usecols))
            )
            orders = self._read_frame_cache(orders_cache)
            if orders is None:
                order_parts = []
                for chunk in self._chunks(orders_path, usecols=order_usecols):
                    self._validate_columns(chunk, orders_path.name, order_required)
                    for column in order_optional:
                        if column not in chunk.columns:
                            chunk[column] = pd.NA
                    part = chunk[chunk["order_id"].map(self._normalize_id).isin(order_ids)]
                    if not part.empty:
                        order_parts.append(part)
                orders = pd.concat(order_parts, ignore_index=True) if order_parts else pd.DataFrame(columns=order_usecols)
                self._write_frame_cache(orders_cache, orders)
            self.orders = {self._normalize_id(row["order_id"]): row for row in orders.to_dict("records") if self._normalize_id(row["order_id"])}
            self.frames = {"feed": feed, "smart": smart}
            self.shift_id = self._normalize_id(shift_id)
            self.driver_id = selected_driver_id
            self.start_clock = feed.iloc[0]["ts"].to_pydatetime()
            self.clock = self.start_clock
            self.end_clock = feed.iloc[-1]["ts"].to_pydatetime()
            self.historical_bids = self._load_historical_bids(self.start_clock)
            self.preferences = {"min_price": None, "max_pickup_km": None, "exclude_to_zone": None}
            self.logs = []
            self.announced_orders = set()
            self.recommended_orders = set()
            self.accepted_order_ids = set()
            return self.state()

    @staticmethod
    def _number(value: Any) -> float | None:
        try:
            number = float(value)
            return number if pd.notna(number) else None
        except (TypeError, ValueError):
            return None


    def _load_historical_bids(self, before_ts: datetime) -> pd.DataFrame:
        path = self.data_dir / "bids.csv"
        if not path.is_file():
            return pd.DataFrame(columns=["bid_ts", "bid_price", "source"])
        try:
            encoding = detect_csv_encoding(path)
            columns = set(pd.read_csv(path, encoding=encoding, nrows=0).columns)
            required = {"bid_ts", "bid_price"}
            if not required.issubset(columns):
                return pd.DataFrame(columns=["bid_ts", "bid_price", "source"])
            usecols = sorted(required | ({"source"} & columns))
            stat = path.stat()
            cache = self._cache_path(
                "bids",
                (stat.st_size, stat.st_mtime_ns, str(pd.Timestamp(before_ts)), tuple(usecols))
            )
            cached = self._read_frame_cache(cache)
            if cached is not None:
                if "source" not in cached.columns:
                    cached["source"] = pd.NA
                return cached[["bid_ts", "bid_price", "source"]]

            parts = []
            for chunk in self._chunks(path, usecols=usecols):
                chunk["bid_ts"] = pd.to_datetime(chunk["bid_ts"], errors="coerce")
                chunk["bid_price"] = pd.to_numeric(chunk["bid_price"], errors="coerce")
                chunk = chunk[
                    (chunk["bid_ts"] < pd.Timestamp(before_ts))
                    & (chunk["bid_price"] > 0)
                ]
                if not chunk.empty:
                    parts.append(chunk)
            if not parts:
                result = pd.DataFrame(columns=["bid_ts", "bid_price", "source"])
            else:
                result = pd.concat(parts, ignore_index=True)
                if "source" not in result.columns:
                    result["source"] = pd.NA
                result = result[["bid_ts", "bid_price", "source"]].sort_values("bid_ts").reset_index(drop=True)
            self._write_frame_cache(cache, result)
            return result
        except (OSError, UnicodeError, ValueError, pd.errors.ParserError):
            return pd.DataFrame(columns=["bid_ts", "bid_price", "source"])

    def _historical_bid_reference(self, source: str | None = None) -> dict[str, int] | None:
        bids = self.historical_bids
        if bids.empty:
            return None
        if source and "source" in bids.columns:
            selected = bids[bids["source"].astype(str).str.lower() == source.lower()]
            if not selected.empty:
                bids = selected
        values = pd.to_numeric(bids["bid_price"], errors="coerce").dropna()
        values = values[values > 0]
        if values.empty:
            return None
        return {
            "median": int(round(float(values.median()))),
            "count": int(values.count())
        }

    def _payload(self, order_id: str, pickup: Any) -> dict[str, Any] | None:
        row = self.orders.get(str(order_id))
        if row is None:
            return None
        created = row.get("created_ts")
        from_zone = row.get("from_zone")
        to_zone = row.get("to_zone")
        return {
            "id": str(order_id),
            "createdAt": str(created) if pd.notna(created) else "",
            "fromZone": from_zone if pd.notna(from_zone) else None,
            "toZone": to_zone if pd.notna(to_zone) else None,
            "passengerPrice": self._number(row.get("passenger_price")),
            "recommendedPrice": self._number(row.get("recommended_price")),
            "tripDistanceM": self._number(row.get("trip_distance_m")),
            "tripDurationS": self._number(row.get("trip_duration_s")),
            "pickupM": self._number(pickup)
        }

    def _filtered(self, order: dict[str, Any]) -> bool:
        price, pickup = order.get("passengerPrice"), order.get("pickupM")
        minimum, maximum = self.preferences["min_price"], self.preferences["max_pickup_km"]
        if minimum is not None and (price is None or price < minimum):
            return True
        if maximum is not None and (pickup is None or pickup > maximum * 1000):
            return True
        excluded = self.preferences["exclude_to_zone"]
        if excluded is None:
            return False
        target_zone = order.get("toZone")
        if target_zone is None:
            return True
        if excluded == "other":
            if str(target_zone).strip().lower() == "other":
                return True
            if not engine.stats.empty and "zone" in engine.stats.columns:
                known_zones = set(
                    pd.to_numeric(engine.stats["zone"], errors="coerce").dropna().astype(int).tolist()
                )
                try:
                    target_number = int(float(target_zone))
                except (TypeError, ValueError):
                    return True
                return target_number not in known_zones
            return True
        return str(target_zone) == str(excluded)

    def state(self) -> dict[str, Any]:
        with self.lock:
            if self.clock is None or self.shift_id is None:
                raise RuntimeError("Сначала загрузите смену")
            feed = self.frames["feed"]
            available = feed[feed["ts"] <= pd.Timestamp(self.clock)]
            snapshot = available.iloc[-1] if not available.empty else feed.iloc[0]
            raw_ids = snapshot.get("order_ids")
            raw_pickups = snapshot.get("pickup_m")
            ids = [] if pd.isna(raw_ids) else [self._normalize_id(x) for x in str(raw_ids).split(";") if self._normalize_id(x)]
            pickups = [] if pd.isna(raw_pickups) else str(raw_pickups).split(";")
            orders = []
            for index, order_id in enumerate(ids):
                item = self._payload(order_id, pickups[index] if index < len(pickups) else None)
                if item:
                    item["filtered"] = self._filtered(item) or self._normalize_id(order_id) in self.skipped_order_ids
                    item["skipped"] = self._normalize_id(order_id) in self.skipped_order_ids
                    orders.append(item)
            smart = self.frames["smart"]
            notification = None
            if not smart.empty:
                active = smart[(smart["sent_ts"] <= pd.Timestamp(self.clock)) & (smart["sent_ts"] + pd.Timedelta(seconds=6) > pd.Timestamp(self.clock))]
                if not active.empty:
                    row = active.iloc[-1]
                    notification = self._payload(self._normalize_id(row["order_id"]), row.get("pickup_m"))
                    if notification:
                        notification_price = self._number(row.get("price"))
                        if notification_price is not None:
                            notification["passengerPrice"] = notification_price
                        notification["driverZone"] = self._number(row.get("driver_zone"))
                        notification["skipped"] = self._normalize_id(notification["id"]) in self.skipped_order_ids
                        notification["filtered"] = self._filtered(notification) or notification["skipped"]
                        sent = row["sent_ts"].to_pydatetime()
                        notification["sentAt"] = sent.strftime("%Y-%m-%d %H:%M:%S")
                        notification["ttlSeconds"] = max(0, 6 - int((self.clock - sent).total_seconds()))
            return {
                "shiftId": self.shift_id,
                "driverId": self.driver_id,
                "clock": self.clock.strftime("%Y-%m-%d %H:%M:%S"),
                "startClock": self.start_clock.strftime("%Y-%m-%d %H:%M:%S"),
                "endClock": self.end_clock.strftime("%Y-%m-%d %H:%M:%S"),
                "finished": self.end_clock is not None and self.clock >= self.end_clock,
                "driverZone": self._number(snapshot.get("driver_zone")),
                "radiusM": self._number(snapshot.get("radius_m")),
                "orders": orders,
                "notification": notification,
                "preferences": self.preferences.copy()
            }

    def recommendations(self, record_events: bool = True) -> dict[str, Any]:
        with self.lock:
            current = self.state()
            ranked = []
            candidate_orders = list(current["orders"])
            notification = current.get("notification")
            if notification:
                existing = next(
                    (order for order in candidate_orders if str(order["id"]) == str(notification["id"])),
                    None
                )
                if existing:
                    existing["passengerPrice"] = notification.get("passengerPrice")
                    existing["pickupM"] = notification.get("pickupM")
                    existing["filtered"] = self._filtered(existing)
                else:
                    candidate_orders.append({**notification, "filtered": self._filtered(notification)})
            for order in candidate_orders:
                price = order.get("passengerPrice")
                pickup = order.get("pickupM")
                distance = order.get("tripDistanceM")
                duration = order.get("tripDurationS")
                if None in (price, pickup, distance, duration):
                    continue
                pickup_seconds = pickup / 8.33
                try:
                    score = engine.score_order(price, distance, duration, pickup, pickup_seconds)
                except ValueError:
                    continue
                order_id = str(order["id"])
                category = score["category"]
                recommendation = {
                    **order,
                    "score": score["drivee_score"],
                    "category": category,
                    "estimatedRubPerKm": score["price_per_km"],
                    "estimatedRubPerMinute": score["price_per_min"],
                    "totalDistanceKm": score["total_distance_km"],
                    "totalTimeMinutes": score["total_time_min"],
                    "recommend": category in {"Хорошая", "Высокая"} and not order["filtered"] and order_id not in self.skipped_order_ids and order_id not in self.accepted_order_ids
                }
                ranked.append(recommendation)
            ranked.sort(key=lambda item: item["score"], reverse=True)
            best = next((item for item in ranked if item["recommend"]), None)
            newly_announced = []
            if best:
                order_id = str(best["id"])
                if order_id not in self.announced_orders:
                    newly_announced.append(best)
                    if record_events:
                        self.announced_orders.add(order_id)
                        phrase = f"Заказ {int(best['passengerPrice'])} рублей. Подача {round(best['pickupM'] / 1000, 1)} километра."
                        self._append(current["clock"], "assistant", order_id, "announce", "", phrase, datetime.now().isoformat(timespec="milliseconds"))
                if order_id not in self.recommended_orders:
                    if record_events:
                        self.recommended_orders.add(order_id)
                        phrase = f"Рекомендую этот заказ. Оценка {best['score']}."
                        self._append(current["clock"], "assistant", order_id, "recommend", "", phrase, datetime.now().isoformat(timespec="milliseconds"))
            return {"orders": ranked, "best": best, "newAnnouncements": newly_announced}

    def record_event(self, action: str, text: str, order_id: str | None = None, bid: float | None = None, real_ts: str | None = None):
        allowed = {"announce", "recommend", "info"}
        if action not in allowed:
            raise ValueError("Недопустимый тип события помощника")
        with self.lock:
            shift_time = self.clock.strftime("%Y-%m-%d %H:%M:%S") if self.clock else ""
            self._append(shift_time, "assistant", order_id, action, bid, text, real_ts or datetime.now().isoformat(timespec="milliseconds"))

    def advance(self, seconds: int) -> dict[str, Any]:
        if seconds < 0 or seconds > 3600:
            raise ValueError("Шаг времени должен быть от 0 до 3600 секунд")
        with self.lock:
            if self.clock is None:
                raise RuntimeError("Сначала загрузите смену")
            self.clock = min(self.clock + timedelta(seconds=seconds), self.end_clock or self.clock)
            return self.state()

    def command(self, text: str, real_ts: str | None = None, record_event: bool = True) -> dict[str, Any]:
        started = time.perf_counter()
        normalized = re.sub(r"\s+", " ", str(text or "").strip().lower())
        normalized = re.sub(r"[!?.,]+", "", normalized)
        if not normalized:
            raise ValueError("Пустая команда")

        match = re.search(r"(\d+(?:[.,]\d+)?)", normalized)
        number = float(match.group(1).replace(",", ".")) if match else None
        if number is None:
            number = next((value for word, value in NUMBER_WORDS.items() if re.search(rf"\b{word}\b", normalized)), None)
        answer = "Не распознал команду."
        intent = "info"
        bid = None
        order_id = None
        needs_ai = False

        with self.lock:
            if self.clock is None or self.shift_id is None:
                if any(term in normalized for term in ("где больше заказов", "где сейчас спрос", "куда сместиться", "куда поехать дальше", "где заказов больше", "где высокий спрос", "здесь мало заказов", "посоветуй зону")):
                    stats = engine.stats.copy()
                    if stats.empty or "zone" not in stats.columns:
                        answer = "В репозитории нет доступной статистики спроса по зонам."
                    else:
                        if "slot_start" in stats.columns:
                            slots = pd.to_datetime(stats["slot_start"], errors="coerce")
                            latest_slot = slots.max()
                            if pd.notna(latest_slot):
                                stats = stats[slots == latest_slot]
                        elif "hour" in stats.columns:
                            hour = datetime.now().hour
                            stats["hour"] = pd.to_numeric(stats["hour"], errors="coerce")
                            hourly = stats[stats["hour"] == hour]
                            if not hourly.empty:
                                stats = hourly
                        score_column = "score" if "score" in stats.columns else (
                            "demand_per_driver" if "demand_per_driver" in stats.columns else "orders"
                        )
                        stats[score_column] = pd.to_numeric(stats[score_column], errors="coerce")
                        top = stats.sort_values(score_column, ascending=False).drop_duplicates("zone").head(3)
                        if top.empty:
                            answer = "По историческим данным не удалось определить зоны спроса."
                        else:
                            places = []
                            for row in top.to_dict("records"):
                                places.append(f"зона {self._normalize_id(row.get('zone'))}")
                            answer = "По последнему доступному интервалу статистики больше спроса в " + ", ".join(places) + "."
                elif any(term in normalized for term in ("какая зона", "в какой зоне", "где я", "моя зона")):
                    answer = "Текущая зона неизвестна: файл с активной лентой смены не загружен."
                elif any(term in normalized for term in ("сколько я заработал", "сколько заработал", "мой заработок", "доход за смену", "сколько поездок")):
                    answer = "Заработок и поездки неизвестны: в доступных справочных CSV этих данных нет."
                elif any(term in normalized for term in ("сколько заказов рядом", "что в ленте", "есть заказы", "принять", "бери", "берём", "берем", "возьми", "согласен", "принимаю", "давай его", "пропусти", "пропустить", "не брать", "откажись", "отклонить", "ставка")):
                    answer = "Для работы с текущими заказами нужен feed_snapshots.csv и orders.csv. Сейчас доступны только историческая статистика зон и расстояния."
                else:
                    answer = "Не распознал команду."
                    needs_ai = True
                # Любой информационный запрос должен получить ответ от подключённой LLM.
                needs_ai = True
                now = datetime.now().isoformat(timespec="milliseconds")
                if record_event:
                    self._append("", "driver", None, "command", None, text, real_ts or now)
                return {
                    "intent": "info",
                    "text": answer,
                    "orderId": None,
                    "bid": None,
                    "needs_ai": needs_ai,
                    "preferences": self.preferences.copy(),
                    "latencyMs": round((time.perf_counter() - started) * 1000, 2)
                }

            current = self.state()
            ranked = self.recommendations(record_events=False)["orders"]
            best = next((item for item in ranked if item.get("recommend")), None)
            top_order = ranked[0] if ranked else None

            min_price = extract_number_after(
                normalized,
                ("только от", "заказы от", "минимум", "не меньше", "не ниже", "цена от", "минимальная цена", "минимальная стоимость")
            )
            max_pickup = extract_number_after(
                normalized,
                ("не дальше", "не больше", "не более", "подача не более", "подача до", "подача максимум", "максимум подачи", "дальше")
            )
            filter_changed = False

            if any(term in normalized for term in ("сброс", "убери фильтр", "сними ограничения", "без ограничений", "сбрось настройки")):
                self.preferences = {"min_price": None, "max_pickup_km": None, "exclude_to_zone": None}
                filter_changed = True
            else:
                if min_price is not None:
                    self.preferences["min_price"] = min_price
                    filter_changed = True
                if max_pickup is not None and any(term in normalized for term in ("км", "километр", "метр")):
                    is_kilometers = "км" in normalized or "километр" in normalized
                    self.preferences["max_pickup_km"] = max_pickup if is_kilometers else max_pickup / 1000
                    filter_changed = True
                if any(term in normalized for term in ("в область не беру", "в область не еду", "в область не езжу", "не беру область", "не еду в область", "без области", "за город не беру", "за город не еду", "пригород не беру", "за пределы города не еду", "выезды за город не беру")):
                    self.preferences["exclude_to_zone"] = "other"
                    filter_changed = True
                zone_number = extract_number_after(
                    normalized,
                    ("не в зону", "исключи зону", "исключить зону", "не еду в зону", "не бери зону", "не брать зону")
                )
                if zone_number is not None:
                    self.preferences["exclude_to_zone"] = str(int(zone_number))
                    filter_changed = True

            if filter_changed:
                answer = "Понял. Ограничения обновлены."
                intent = "filter"
            elif any(term in normalized for term in ("сколько я заработал", "сколько заработал", "мой заработок", "доход за смену", "сколько поездок")):
                answer = "В этом фрагменте нет итогов поездок. Точный заработок неизвестен."
            elif any(term in normalized for term in ("где больше заказов", "где сейчас спрос", "куда сместиться", "куда поехать дальше", "где заказов больше", "где высокий спрос", "здесь мало заказов")):
                driver_zone = current["driverZone"]
                if driver_zone is None:
                    answer = "Не вижу вашу зону. В ленте сейчас {} заказов.".format(len(current["orders"]))
                else:
                    zones = engine.get_zone_recommendations(
                        current_zone=int(driver_zone),
                        hour=self.clock.hour,
                        top_n=1,
                        current_ts=self.clock
                    )
                    if zones.empty:
                        answer = "По статистике не удалось выбрать другую зону."
                    else:
                        target = zones.iloc[0]
                        target_zone = self._normalize_id(target.get("zone"))
                        distance = self._number(target.get("distance_km"))
                        answer = f"По историческому спросу попробуйте зону {target_zone}"
                        if distance is not None:
                            answer += f", примерно {distance:.1f} километра"
                        answer += "." 
            elif any(term in normalized for term in ("сколько заказов рядом", "что в ленте", "есть заказы")):
                answer = f"В ленте {len(current['orders'])} заказов."
            elif any(term in normalized for term in ("какая зона", "в какой зоне", "где я", "где я нахожусь", "моя зона")):
                driver_zone = current["driverZone"]
                answer = f"Вы в зоне {driver_zone}." if driver_zone is not None else "Не удалось определить вашу текущую зону."
            elif any(term in normalized for term in ("сколько поставить", "какую ставку", "какую цену предложить", "за сколько возьмут", "за сколько возьмёшь", "сколько предложить")):
                if best:
                    price = best.get("passengerPrice")
                    suggested = best.get("recommendedPrice")
                    order_id = str(best["id"])
                    if suggested is not None:
                        answer = f"Заказ {int(price)} рублей. Ориентир приложения {int(suggested)} рублей."
                    else:
                        answer = f"Заказ {int(price)} рублей."
                    notification = current.get("notification")
                    source = "smartnotif" if notification and str(notification.get("id")) == order_id else "feed"
                    reference = self._historical_bid_reference(source)
                    if reference:
                        answer += (
                            f" По {reference['count']} прошлым ставкам из этого источника "
                            f"медиана составила {reference['median']} рублей."
                        )
                    answer += " Это исторический ориентир, не прогноз победы."
                else:
                    answer = "Сейчас нет подходящего заказа."
            elif any(term in normalized for term in ("ставь", "поставь", "предложи", "моя цена", "моя ставка", "ставка")) and number is not None:
                bid = number
                if best or top_order:
                    target = best or top_order
                    order_id = str(target["id"])
                    answer = f"Понял. Ставка {int(bid)} рублей для заказа {order_id} записана в симуляции."
                    intent = "bid"
                else:
                    answer = "Сейчас нет подходящего заказа для ставки."
            elif any(term in normalized for term in ("пропусти", "пропустить", "не брать", "откажись", "отклонить")):
                if best or top_order:
                    target = best or top_order
                    order_id = str(target["id"])
                    self.recommended_orders.add(order_id)
                    self.skipped_order_ids.add(self._normalize_id(order_id))
                    answer = "Понял. Заказ пропущен."
                    intent = "skip"
                else:
                    answer = "Сейчас нет выбранного заказа."
            elif any(term in normalized for term in ("бери", "берём", "берем", "принять", "возьми", "согласен", "принимаю", "давай его")):
                price_match = re.search(r"\bза\s+(\d+(?:[.,]\d+)?)", normalized)
                requested_price = float(price_match.group(1).replace(",", ".")) if price_match else None
                candidates = [item for item in ranked if not item.get("filtered")]
                if requested_price is not None:
                    target = next((item for item in candidates if self._number(item.get("passengerPrice")) == requested_price), None)
                else:
                    target = best or next((item for item in candidates if item.get("recommend")), None)
                if target:
                    order_id = str(target["id"])
                    answer = f"Понял. Заказ {order_id} за {int(target['passengerPrice'])} рублей принят в симуляции."
                    intent = "accept"
                else:
                    answer = "Не нашёл подходящий заказ с указанной ценой." if requested_price is not None else "Сейчас нет подходящего заказа."
            elif any(term in normalized for term in ("повтори", "ещё раз", "еще раз", "что ты предложил")):
                if best:
                    order_id = str(best["id"])
                    answer = f"Заказ {int(best['passengerPrice'])} рублей. Подача {round(best['pickupM'] / 1000, 1)} км."
                else:
                    answer = "Подходящего заказа сейчас нет."

            now = datetime.now().isoformat(timespec="milliseconds")
            shift_time = self.clock.strftime("%Y-%m-%d %H:%M:%S") if self.clock else ""
            if record_event:
                self._append(shift_time, "driver", order_id, "command", bid, text, real_ts or now)
            if intent in {"accept", "skip"} and order_id:
                self.recommended_orders.add(order_id)
                if intent == "accept":
                    self.accepted_order_ids.add(self._normalize_id(order_id))
                    self.skipped_order_ids.discard(self._normalize_id(order_id))
                else:
                    self.accepted_order_ids.discard(self._normalize_id(order_id))

        return {
            "intent": intent,
            "text": answer,
            "orderId": order_id,
            "bid": bid,
            "preferences": self.preferences.copy(),
            "needs_ai": intent == "info",
            "latencyMs": round((time.perf_counter() - started) * 1000, 2)
        }

    def record_trip_completion(self, order_id: str, amount: float, real_ts: str | None = None) -> dict[str, Any]:
        if not order_id or len(str(order_id)) > 100:
            raise ValueError("Некорректный идентификатор заказа")
        if not pd.notna(amount) or float(amount) < 0:
            raise ValueError("Некорректная сумма поездки")
        with self.lock:
            if self.clock is None or self.shift_id is None:
                raise RuntimeError("Сначала загрузите смену")
            normalized_order_id = self._normalize_id(order_id)
            if normalized_order_id not in self.orders:
                raise ValueError("Заказ не относится к загруженной смене")
            if normalized_order_id not in self.accepted_order_ids:
                raise ValueError("Сначала примите заказ")
            if any(
                row.get("action") == "trip_complete"
                and self._normalize_id(row.get("order_id")) == normalized_order_id
                for row in self.logs
            ):
                raise ValueError("Эта поездка уже учтена")
            shift_time = self.clock.strftime("%Y-%m-%d %H:%M:%S")
            self._append(
                shift_time, "driver", normalized_order_id, "trip_complete",
                float(amount), "Поездка завершена", real_ts or datetime.now().isoformat(timespec="milliseconds")
            )
            return self.shift_summary()

    def shift_summary(self) -> dict[str, Any]:
        with self.lock:
            if self.clock is None or self.start_clock is None:
                raise RuntimeError("Сначала загрузите смену")
            completed = [
                row for row in self.logs
                if row.get("action") == "trip_complete"
                and self._normalize_id(row.get("order_id")) in self.orders
                and row.get("ts")
                and self.start_clock.strftime("%Y-%m-%d %H:%M:%S") <= str(row["ts"]) <= self.clock.strftime("%Y-%m-%d %H:%M:%S")
            ]
            earnings = sum(float(row.get("bid") or 0) for row in completed)
            work_minutes = max(0, int((self.clock - self.start_clock).total_seconds() // 60))
            return {
                "shiftId": self.shift_id,
                "start": self.start_clock.strftime("%Y-%m-%d %H:%M:%S"),
                "end": self.clock.strftime("%Y-%m-%d %H:%M:%S"),
                "earnings": round(earnings, 2),
                "rides": len(completed),
                "workMinutes": work_minutes,
                "idleMinutes": None,
                "advice": (
                    "Доход и число поездок рассчитаны по завершённым поездкам текущей симуляции."
                    if completed else
                    "В этой смене пока нет завершённых поездок. Доход появится после завершения заказа."
                ),
            }

    def record_driver_event(self, action: str, text: str, order_id: str | None = None, bid: float | None = None, real_ts: str | None = None):
        allowed = {"accept", "skip", "bid"}
        if action not in allowed:
            raise ValueError("Недопустимый тип действия водителя")
        with self.lock:
            normalized_order_id = self._normalize_id(order_id) if order_id else ""
            if action in {"accept", "skip"} and normalized_order_id:
                if normalized_order_id not in self.orders:
                    raise ValueError("Заказ не относится к загруженной смене")
                if action == "accept":
                    self.accepted_order_ids.add(normalized_order_id)
                else:
                    self.accepted_order_ids.discard(normalized_order_id)
            shift_time = self.clock.strftime("%Y-%m-%d %H:%M:%S") if self.clock else ""
            self._append(shift_time, "driver", order_id, "command", bid, text, real_ts or datetime.now().isoformat(timespec="milliseconds"))

    def log_assistant(self, action: str, text: str, order_id: str | None = None, bid: float | None = None):
        with self.lock:
            shift_time = self.clock.strftime("%Y-%m-%d %H:%M:%S") if self.clock else ""
            self._append(shift_time, "assistant", order_id, action, bid, text, datetime.now().isoformat(timespec="milliseconds"))

    def _append(self, ts: str, speaker: str, order_id: str | None, action: str, bid: float | None, text: str, real_ts: str):
        if len(self.logs) >= 50_000:
            del self.logs[:10_000]
        self.logs.append({"ts": ts, "speaker": speaker, "order_id": order_id or "", "action": action, "bid": bid if bid is not None else "", "text": str(text)[:4000], "real_ts": str(real_ts)[:64]})

    def export_logs(self) -> str:
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=["ts", "speaker", "order_id", "action", "bid", "text", "real_ts"])
        writer.writeheader()
        with self.lock:
            for row in self.logs:
                safe_row = {}
                for key, value in row.items():
                    if isinstance(value, str) and value.lstrip(" \\t\\r\\n")[:1] in {"=", "+", "-", "@"}:
                        safe_row[key] = "'" + value
                    else:
                        safe_row[key] = value
                writer.writerow(safe_row)
        return output.getvalue()

    def save_logs(self) -> str:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text(self.export_logs(), encoding="utf-8")
        return str(self.log_path)
