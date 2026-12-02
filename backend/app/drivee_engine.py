
import pandas as pd


class DriveeEngine:
    def __init__(
        self,
        stats,
        distances,
        time_limit=45.73,
        distance_limit=157.2,
        score_thresholds=(32.39, 38.73, 46.70)
    ):
        self.stats = stats.copy()
        self.distances = distances.copy()

        self.time_limit = time_limit
        self.distance_limit = distance_limit
        self.score_thresholds = score_thresholds

        self.stats["zone"] = pd.to_numeric(
            self.stats["zone"], errors="coerce"
        )

        self.distances["zone_a"] = pd.to_numeric(
            self.distances["zone_a"], errors="coerce"
        )

        self.distances["zone_b"] = pd.to_numeric(
            self.distances["zone_b"], errors="coerce"
        )

    def score_order(
        self,
        passenger_price,
        trip_distance_m,
        trip_duration_s,
        pickup_m,
        pickup_s
    ):
        values = [
            passenger_price,
            trip_distance_m,
            trip_duration_s,
            pickup_m,
            pickup_s
        ]

        if any(pd.isna(value) for value in values):
            raise ValueError("Недостаточно данных для оценки заказа")

        total_distance_km = (
            float(trip_distance_m) + float(pickup_m)
        ) / 1000

        total_time_min = (
            float(trip_duration_s) + float(pickup_s)
        ) / 60

        if total_distance_km <= 0 or total_time_min <= 0:
            raise ValueError("Расстояние и время должны быть больше нуля")

        price_per_km = float(passenger_price) / total_distance_km
        price_per_min = float(passenger_price) / total_time_min

        time_score = min(price_per_min / self.time_limit, 1)
        distance_score = min(price_per_km / self.distance_limit, 1)

        drivee_score = (
            time_score * 0.7 +
            distance_score * 0.3
        ) * 100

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
            "distance_score": round(distance_score * 100, 2)
        }

    def get_zone_recommendations(
        self,
        current_zone,
        hour,
        top_n=5
    ):
        current_zone = int(current_zone)

        candidates = self.stats[
            self.stats["hour"] == hour
        ].copy()

        nearby = self.distances[
            self.distances["zone_a"] == current_zone
        ][["zone_b", "distance_km"]]

        candidates = candidates.merge(
            nearby,
            left_on="zone",
            right_on="zone_b",
            how="inner"
        )

        candidates = candidates[
            candidates["zone"] != current_zone
        ].copy()

        if candidates.empty:
            return candidates

        candidates["distance_score"] = (
            1 - candidates["distance_km"].rank(pct=True)
        ) * 100

        candidates["recommendation_score"] = (
            candidates["score"] * 0.75
            + candidates["distance_score"] * 0.25
        )

        return candidates.sort_values(
            "recommendation_score",
            ascending=False
        )[
            [
                "zone",
                "score",
                "distance_km",
                "recommendation_score",
                "demand_per_driver"
            ]
        ].head(top_n).round(2)
