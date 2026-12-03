import math

import pandas as pd


class DriveeEngine:
    def __init__(
        self,
        stats=None,
        distances=None,
        time_limit=45.73,
        distance_limit=157.2,
        score_thresholds=(32.39, 38.73, 46.70)
    ):
        self.stats = pd.DataFrame() if stats is None else stats.copy()
        self.distances = pd.DataFrame() if distances is None else distances.copy()
        self.time_limit = float(time_limit)
        self.distance_limit = float(distance_limit)
        self.score_thresholds = score_thresholds

        for column in ("zone", "hour", "orders", "driver_slots", "demand_per_driver", "score"):
            if column in self.stats:
                self.stats[column] = pd.to_numeric(self.stats[column], errors="coerce")
        if "slot_start" in self.stats:
            self.stats["slot_start"] = pd.to_datetime(self.stats["slot_start"], errors="coerce")

        for column in ("zone_a", "zone_b", "distance_km"):
            if column in self.distances:
                self.distances[column] = pd.to_numeric(self.distances[column], errors="coerce")

    def score_order(self, passenger_price, trip_distance_m, trip_duration_s, pickup_m, pickup_s):
        try:
            values = [float(value) for value in (
                passenger_price, trip_distance_m, trip_duration_s, pickup_m, pickup_s
            )]
        except (TypeError, ValueError):
            raise ValueError("Все параметры заказа должны быть числами")

        if not all(math.isfinite(value) for value in values):
            raise ValueError("Параметры заказа должны быть конечными числами")

        price, trip_m, trip_s, pickup_distance, pickup_seconds = values
        if price < 0 or min(trip_m, trip_s, pickup_distance, pickup_seconds) < 0:
            raise ValueError("Цена, расстояния и время не могут быть отрицательными")

        total_distance_km = (trip_m + pickup_distance) / 1000
        total_time_min = (trip_s + pickup_seconds) / 60
        if total_distance_km <= 0 or total_time_min <= 0:
            raise ValueError("Расстояние и время должны быть больше нуля")

        price_per_km = price / total_distance_km
        price_per_min = price / total_time_min
        time_score = min(price_per_min / self.time_limit, 1)
        distance_score = min(price_per_km / self.distance_limit, 1)
        drivee_score = (time_score * 0.7 + distance_score * 0.3) * 100

        q1, q2, q3 = self.score_thresholds
        if drivee_score <= q1:
            category = "Низкая"
        elif drivee_score <= q2:
            category = "Средняя"
        elif drivee_score <= q3:
            category = "Хорошая"
        else:
            category = "Высокая"

        return {
            "drivee_score": round(drivee_score, 2),
            "category": category,
            "price_per_km": round(price_per_km, 2),
            "price_per_min": round(price_per_min, 2),
            "time_score": round(time_score * 100, 2),
            "distance_score": round(distance_score * 100, 2),
            "total_distance_km": round(total_distance_km, 2),
            "total_time_min": round(total_time_min, 2)
        }

    def get_zone_recommendations(self, current_zone, hour, top_n=5, current_ts=None):
        columns = ["zone", "score", "distance_km", "recommendation_score", "demand_per_driver"]
        if self.stats.empty or "zone" not in self.stats.columns:
            return pd.DataFrame(columns=columns)

        candidates = self.stats.copy()
        if current_ts is not None and "slot_start" in candidates.columns:
            moment = pd.to_datetime(current_ts, errors="coerce")
            if pd.notna(moment):
                last_completed_slot = moment.floor("15min") - pd.Timedelta(minutes=15)
                slot_values = pd.to_datetime(candidates["slot_start"], errors="coerce")
                eligible = candidates[slot_values <= last_completed_slot].copy()
                if eligible.empty:
                    candidates = eligible
                else:
                    eligible_slots = pd.to_datetime(eligible["slot_start"], errors="coerce")
                    latest_slot = eligible_slots.max()
                    candidates = eligible[eligible_slots == latest_slot].copy()
        elif "hour" in candidates.columns:
            candidates = candidates[candidates["hour"].isna() | (candidates["hour"] == hour)]

        if "score" not in candidates.columns:
            if "demand_per_driver" not in candidates.columns:
                if {"orders", "driver_slots"}.issubset(candidates.columns):
                    denominator = candidates["driver_slots"].replace(0, float("nan"))
                    candidates["demand_per_driver"] = candidates["orders"] / denominator
                elif "orders" in candidates.columns:
                    candidates["demand_per_driver"] = candidates["orders"]
                else:
                    candidates["demand_per_driver"] = 0.0
            values = pd.to_numeric(candidates["demand_per_driver"], errors="coerce").fillna(0)
            maximum = values.max()
            candidates["score"] = values / maximum * 100 if maximum > 0 else 0.0

        candidates = candidates[candidates["zone"] != int(current_zone)].copy()
        candidates["score"] = pd.to_numeric(candidates["score"], errors="coerce").fillna(0)
        if "demand_per_driver" not in candidates.columns:
            candidates["demand_per_driver"] = pd.NA

        if {"zone_a", "zone_b", "distance_km"}.issubset(self.distances.columns):
            nearby = self.distances[
                self.distances["zone_a"] == int(current_zone)
            ][["zone_b", "distance_km"]].drop_duplicates("zone_b")
            candidates = candidates.merge(nearby, left_on="zone", right_on="zone_b", how="left")
        else:
            candidates["distance_km"] = pd.NA

        if candidates.empty:
            return pd.DataFrame(columns=columns)

        distance = pd.to_numeric(candidates["distance_km"], errors="coerce")
        if distance.notna().any():
            maximum = distance.max()
            candidates["distance_score"] = (
                (1 - distance / maximum) * 100 if maximum > 0 else 100
            )
            candidates["distance_score"] = candidates["distance_score"].fillna(0)
            candidates["recommendation_score"] = (
                candidates["score"] * 0.75 + candidates["distance_score"] * 0.25
            )
        else:
            candidates["recommendation_score"] = candidates["score"]

        return candidates.sort_values(
            ["recommendation_score", "score"], ascending=False
        )[columns].head(max(1, int(top_n))).round(2).reset_index(drop=True)
