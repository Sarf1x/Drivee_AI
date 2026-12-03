from __future__ import annotations

import csv
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from app.csv_runtime import get_data_dir


class ShiftSimulator:
    REQUIRED_FILES = {
        "feed_snapshots.csv": {"shift_id", "driver_id", "ts", "driver_zone", "radius_m", "order_ids", "pickup_m"},
        "smart_notifications.csv": {"shift_id", "driver_id", "order_id", "sent_ts", "driver_zone", "price", "pickup_m", "wave"},
        "orders.csv": {"order_id", "created_ts", "from_zone", "to_zone", "trip_distance_m", "trip_duration_s", "passenger_price", "recommended_price"},
    }

    def __init__(self, data_dir: Path | None = None, log_path: Path | None = None):
        self.data_dir = data_dir or get_data_dir()
        self.log_path = log_path or self.data_dir / "log.csv"
        self.lock = threading.RLock()
        self.frames: dict[str, pd.DataFrame] = {}
        self.shift_id: str | None = None
        self.driver_id: str | None = None
        self.clock: datetime | None = None
        self.started_at = 0.0
        self.last_state: dict[str, Any] = {}
        self.preferences: dict[str, Any] = {"min_price": None, "max_pickup_km": None, "exclude_to_zone": None}
        self.logs: list[dict[str, Any]] = []

    @staticmethod
    def _read(path: Path) -> pd.DataFrame:
        errors = []
        for encoding in ("utf-8", "utf-8-sig", "cp1251"):
            try:
                return pd.read_csv(path, encoding=encoding, low_memory=False)
            except UnicodeDecodeError as error:
                errors.append(error)
        raise ValueError(f"Не удалось прочитать {path.name}") from errors[-1]

    def _load_frames(self) -> dict[str, pd.DataFrame]:
        loaded = {}
        for filename, required in self.REQUIRED_FILES.items():
            path = self.data_dir / filename
            if not path.is_file():
                raise FileNotFoundError(f"Не найден обязательный файл: {filename}")
            frame = self._read(path)
            missing = required - set(frame.columns)
            if missing:
                raise ValueError(f"{filename}: отсутствуют столбцы {', '.join(sorted(missing))}")
            loaded[filename] = frame
        return loaded

    def available_shifts(self) -> list[dict[str, Any]]:
        frames = self._load_frames()
        feed = frames["feed_snapshots.csv"]
        shifts = feed[["shift_id", "driver_id", "ts"]].copy()
        shifts["ts"] = pd.to_datetime(shifts["ts"], errors="coerce")
        result = shifts.groupby(["shift_id", "driver_id"], dropna=True).agg(
            start=("ts", "min"), end=("ts", "max"), snapshots=("ts", "size")
        ).reset_index()
        return [
            {
                "shift_id": str(row.shift_id),
                "driver_id": str(row.driver_id),
                "start": row.start.strftime("%Y-%m-%d %H:%M:%S") if pd.notna(row.start) else None,
                "end": row.end.strftime("%Y-%m-%d %H:%M:%S") if pd.notna(row.end) else None,
                "snapshots": int(row.snapshots)
            }
            for row in result.itertuples(index=False)
        ]

    def load_shift(self, shift_id: str, start_ts: str | None = None) -> dict[str, Any]:
        with self.lock:
            self.frames = self._load_frames()
            feed = self.frames["feed_snapshots.csv"].copy()
            smart = self.frames["smart_notifications.csv"].copy()
            orders = self.frames["orders.csv"].copy()
            for frame in (feed, smart):
                frame["shift_id"] = frame["shift_id"].astype(str)
            feed = feed[feed["shift_id"] == str(shift_id)].copy()
            smart = smart[smart["shift_id"] == str(shift_id)].copy()
            if feed.empty:
                raise ValueError(f"Смена {shift_id} не найдена в снимках ленты")
            feed["ts"] = pd.to_datetime(feed["ts"], errors="coerce")
            smart["sent_ts"] = pd.to_datetime(smart["sent_ts"], errors="coerce")
            orders["order_id"] = orders["order_id"].astype(str)
            feed = feed.dropna(subset=["ts"]).sort_values("ts").reset_index(drop=True)
            smart = smart.dropna(subset=["sent_ts"]).sort_values("sent_ts").reset_index(drop=True)
            if start_ts:
                requested = pd.to_datetime(start_ts, errors="coerce")
                if pd.isna(requested):
                    raise ValueError("Некорректный формат start_ts")
                feed = feed[feed["ts"] >= requested].reset_index(drop=True)
                smart = smart[smart["sent_ts"] >= requested].reset_index(drop=True)
            if feed.empty:
                raise ValueError("Для выбранного времени нет снимков смены")
            self.frames = {
                "feed_snapshots.csv": feed,
                "smart_notifications.csv": smart,
                "orders.csv": orders
            }
            self.shift_id = str(shift_id)
            self.driver_id = str(feed.iloc[0]["driver_id"])
            self.clock = feed.iloc[0]["ts"].to_pydatetime()
            self.started_at = time.perf_counter()
            self.preferences = {"min_price": None, "max_pickup_km": None, "exclude_to_zone": None}
            self.logs = []
            self.last_state = {}
            return self.state()

    @staticmethod
    def _safe_number(value: Any) -> float | None:
        try:
            number = float(value)
            return number if pd.notna(number) else None
        except (TypeError, ValueError):
            return None

    def _order_map(self) -> dict[str, dict[str, Any]]:
        orders = self.frames["orders.csv"]
        result = {}
        for row in orders.to_dict("records"):
            order_id = str(row.get("order_id"))
            result[order_id] = row
        return result

    def _order_payload(self, order_id: str, pickup_m: Any) -> dict[str, Any] | None:
        row = self._order_map().get(str(order_id))
        if not row:
            return None
        price = self._safe_number(row.get("passenger_price"))
        trip_m = self._safe_number(row.get("trip_distance_m"))
        trip_s = self._safe_number(row.get("trip_duration_s"))
        pickup = self._safe_number(pickup_m)
        return {
            "id": str(order_id),
            "createdAt": str(row.get("created_ts", "")),
            "fromZone": row.get("from_zone"),
            "toZone": row.get("to_zone"),
            "passengerPrice": price,
            "recommendedPrice": self._safe_number(row.get("recommended_price")),
            "tripDistanceM": trip_m,
            "tripDurationS": trip_s,
            "pickupM": pickup,
        }

    def state(self) -> dict[str, Any]:
        with self.lock:
            if self.clock is None or self.shift_id is None:
                raise RuntimeError("Сначала загрузите смену")
            feed = self.frames["feed_snapshots.csv"]
            eligible = feed[feed["ts"] <= pd.Timestamp(self.clock)]
            snapshot = eligible.iloc[-1] if not eligible.empty else feed.iloc[0]
            ids = [value for value in str(snapshot.get("order_ids") or "").split(";") if value and value.lower() != "nan"]
            pickups = [value for value in str(snapshot.get("pickup_m") or "").split(";")]
            orders = []
            for index, order_id in enumerate(ids):
                pickup = pickups[index] if index < len(pickups) else None
                item = self._order_payload(order_id, pickup)
                if item:
                    item["filtered"] = self._is_filtered(item)
                    orders.append(item)
            smart = self.frames["smart_notifications.csv"]
            active = smart[
                (smart["sent_ts"] <= pd.Timestamp(self.clock))
                & (smart["sent_ts"] + pd.Timedelta(seconds=6) >= pd.Timestamp(self.clock))
            ]
            notification = None
            if not active.empty:
                row = active.iloc[-1]
                notification = self._order_payload(str(row["order_id"]), row["pickup_m"])
                if notification:
                    notification["sentAt"] = row["sent_ts"].strftime("%Y-%m-%d %H:%M:%S")
                    notification["ttlSeconds"] = max(0, 6 - int((self.clock - row["sent_ts"].to_pydatetime()).total_seconds()))
            self.last_state = {
                "shiftId": self.shift_id,
                "driverId": self.driver_id,
                "clock": self.clock.strftime("%Y-%m-%d %H:%M:%S"),
                "driverZone": self._safe_number(snapshot.get("driver_zone")),
                "radiusM": self._safe_number(snapshot.get("radius_m")),
                "orders": orders,
                "notification": notification,
                "preferences": self.preferences.copy()
            }
            return self.last_state

    def _is_filtered(self, order: dict[str, Any]) -> bool:
        price = order.get("passengerPrice")
        pickup = order.get("pickupM")
        if self.preferences["min_price"] is not None and price is not None and price < self.preferences["min_price"]:
            return True
        if self.preferences["max_pickup_km"] is not None and pickup is not None and pickup > self.preferences["max_pickup_km"] * 1000:
            return True
        if self.preferences["exclude_to_zone"] is not None and str(order.get("toZone")) == str(self.preferences["exclude_to_zone"]):
            return True
        return False

    def advance(self, seconds: int) -> dict[str, Any]:
        if seconds < 0 or seconds > 3600:
            raise ValueError("Шаг времени должен быть от 0 до 3600 секунд")
        with self.lock:
            if self.clock is None:
                raise RuntimeError("Сначала загрузите смену")
            self.clock += timedelta(seconds=seconds)
            return self.state()

    def command(self, text: str, real_ts: str | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        normalized = re.sub(r"\s+", " ", str(text or "").strip().lower())
        if not normalized:
            raise ValueError("Пустая команда")
        answer = "Понял."
        action = "info"
        bid = None
        order_id = None
        if "только от" in normalized or "минимум" in normalized or "не меньше" in normalized:
            match = re.search(r"(\d+(?:[.,]\d+)?)", normalized)
            if match:
                self.preferences["min_price"] = float(match.group(1).replace(",", "."))
                answer = f"Только заказы от {int(self.preferences['min_price'])} рублей."
            action = "info"
        elif "не дальше" in normalized or "подач" in normalized and "км" in normalized:
            match = re.search(r"(\d+(?:[.,]\d+)?)\s*км", normalized)
            if match:
                self.preferences["max_pickup_km"] = float(match.group(1).replace(",", "."))
                answer = f"Подача не дальше {self.preferences['max_pickup_km']:g} километров."
            action = "info"
        elif "не в область" in normalized or "исключи зону" in normalized:
            match = re.search(r"(\d+)", normalized)
            if match:
                self.preferences["exclude_to_zone"] = match.group(1)
                answer = f"Исключил направление в зону {match.group(1)}."
            action = "info"
        elif "сброс" in normalized or "убери фильтр" in normalized:
            self.preferences = {"min_price": None, "max_pickup_km": None, "exclude_to_zone": None}
            answer = "Ограничения сброшены."
        elif "сколько" in normalized and ("заработ" in normalized or "доход" in normalized):
            answer = "Итоги смены будут доступны по данным завершённых поездок, если они присутствуют в предоставленном наборе."
        elif "где" in normalized and ("заказ" in normalized or "спрос" in normalized):
            answer = "Сейчас покажу доступные заказы в ленте."
        elif re.search(r"\b(бери|принять|возьми)\b", normalized):
            action = "command"
            answer = "Заказ можно отметить в симуляторе; фактическое принятие в Drivee не подключено."
        elif "пропусти" in normalized or "пропустить" in normalized:
            action = "command"
            answer = "Заказ пропущен в симуляторе."
        else:
            answer = "Команду не распознал. Скажи: «только от 300 рублей», «не дальше 3 км», «сбрось фильтры» или спроси о заказах."
        response_started = time.perf_counter()
        event_time = self.clock.strftime("%Y-%m-%d %H:%M:%S") if self.clock else ""
        real_start = datetime.now().isoformat(timespec="milliseconds")
        self._append_log(event_time, "driver", order_id, "command", bid, text, real_ts or real_start)
        self._append_log(event_time, "assistant", order_id, action, bid, answer, datetime.now().isoformat(timespec="milliseconds"))
        return {"intent": action, "text": answer, "preferences": self.preferences.copy(), "latencyMs": round((time.perf_counter() - started) * 1000, 2)}

    def log_assistant(self, action: str, text: str, order_id: str | None = None, bid: float | None = None):
        event_time = self.clock.strftime("%Y-%m-%d %H:%M:%S") if self.clock else ""
        self._append_log(event_time, "assistant", order_id, action, bid, text, datetime.now().isoformat(timespec="milliseconds"))

    def _append_log(self, ts: str, speaker: str, order_id: str | None, action: str, bid: float | None, text: str, real_ts: str):
        row = {"ts": ts, "speaker": speaker, "order_id": order_id or "", "action": action, "bid": bid if bid is not None else "", "text": str(text), "real_ts": real_ts}
        self.logs.append(row)

    def export_logs(self) -> str:
        from io import StringIO
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=["ts", "speaker", "order_id", "action", "bid", "text", "real_ts"])
        writer.writeheader()
        writer.writerows(self.logs)
        return output.getvalue()

    def save_logs(self) -> str:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text(self.export_logs(), encoding="utf-8")
        return str(self.log_path)
