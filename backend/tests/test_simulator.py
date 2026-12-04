import pandas as pd
import pytest

from app.simulator import ShiftSimulator


def make_data(tmp_path):
    pd.DataFrame([
        {
            "shift_id": 10,
            "driver_id": 20,
            "ts": "2026-12-01 10:00:00",
            "driver_zone": 1,
            "radius_m": 5000,
            "order_ids": "100;101",
            "pickup_m": "500;1500"
        },
        {
            "shift_id": 10,
            "driver_id": 20,
            "ts": "2026-12-01 10:00:10",
            "driver_zone": 1,
            "radius_m": 5000,
            "order_ids": "101",
            "pickup_m": "1400"
        }
    ]).to_csv(tmp_path / "feed_snapshots.csv", index=False)
    pd.DataFrame([
        {
            "shift_id": 10,
            "driver_id": 20,
            "order_id": 100,
            "sent_ts": "2026-12-01 10:00:02",
            "driver_zone": 1,
            "price": 370,
            "pickup_m": 500,
            "wave": 1
        }
    ]).to_csv(tmp_path / "smart_notifications.csv", index=False)
    pd.DataFrame([
        {
            "order_id": 100,
            "created_ts": "2026-12-01 10:00:00",
            "from_zone": 1,
            "to_zone": 2,
            "trip_distance_m": 3000,
            "trip_duration_s": 600,
            "passenger_price": 300,
            "recommended_price": 320
        },
        {
            "order_id": 101,
            "created_ts": "2026-12-01 10:00:01",
            "from_zone": 1,
            "to_zone": 3,
            "trip_distance_m": 5000,
            "trip_duration_s": 900,
            "passenger_price": 450,
            "recommended_price": 450
        }
    ]).to_csv(tmp_path / "orders.csv", index=False)


def test_basic_identity_question_is_routed_to_ai(tmp_path):
    simulator = ShiftSimulator(data_dir=tmp_path)
    result = simulator.command("Ты кто")
    assert result["intent"] == "info"
    assert result["needs_ai"] is True


def test_load_shift_from_reduced_csv_without_outcome_columns(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    state = simulator.load_shift("10")
    assert state["shiftId"] == "10"
    assert [order["id"] for order in state["orders"]] == ["100", "101"]
    assert state["notification"] is None
    state = simulator.advance(2)
    assert state["notification"]["id"] == "100"
    assert state["notification"]["passengerPrice"] == 370
    scored = simulator.recommendations(record_events=False)
    smart_order = next(item for item in scored["orders"] if item["id"] == "100")
    assert smart_order["passengerPrice"] == 370


def test_simulator_uses_latest_snapshot_only_after_clock_advances(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    state = simulator.advance(10)
    assert [order["id"] for order in state["orders"]] == ["101"]


def test_voice_command_sets_filter_and_creates_log_rows(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    result = simulator.command("Только от 400 рублей")
    assert result["preferences"]["min_price"] == 400
    filtered = {order["id"]: order["filtered"] for order in simulator.state()["orders"]}
    assert filtered == {"100": True, "101": False}
    assert len(simulator.logs) == 1
    assert simulator.logs[0]["speaker"] == "driver"
    assert simulator.logs[0]["action"] == "command"


def test_missing_required_column_returns_clear_error(tmp_path):
    make_data(tmp_path)
    pd.DataFrame([{"shift_id": 10}]).to_csv(tmp_path / "feed_snapshots.csv", index=False)
    simulator = ShiftSimulator(data_dir=tmp_path)
    with pytest.raises(ValueError, match="отсутствуют столбцы"):
        simulator.load_shift("10")



def test_load_shift_without_optional_smart_file_and_recommended_price(tmp_path):
    make_data(tmp_path)
    (tmp_path / "smart_notifications.csv").unlink()
    orders = pd.read_csv(tmp_path / "orders.csv").drop(columns=["recommended_price"])
    orders.to_csv(tmp_path / "orders.csv", index=False)
    simulator = ShiftSimulator(data_dir=tmp_path)
    state = simulator.load_shift("10")
    assert state["notification"] is None
    assert len(state["orders"]) == 2
    assert simulator.recommendations()["best"] is not None



def test_load_shift_with_reduced_optional_columns(tmp_path):
    make_data(tmp_path)
    feed = pd.read_csv(tmp_path / "feed_snapshots.csv").drop(columns=["radius_m"])
    feed.to_csv(tmp_path / "feed_snapshots.csv", index=False)
    smart = pd.read_csv(tmp_path / "smart_notifications.csv").drop(columns=["driver_id", "driver_zone", "wave"])
    smart.to_csv(tmp_path / "smart_notifications.csv", index=False)
    orders = pd.read_csv(tmp_path / "orders.csv").drop(columns=["created_ts", "recommended_price"])
    orders.to_csv(tmp_path / "orders.csv", index=False)
    simulator = ShiftSimulator(data_dir=tmp_path)
    state = simulator.load_shift("10")
    assert state["shiftId"] == "10"
    assert state["radiusM"] is None
    assert len(state["orders"]) == 2
    state = simulator.advance(2)
    assert state["notification"]["passengerPrice"] == 370



def test_driver_actions_are_saved_to_log(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    simulator.record_driver_event("accept", "Принял заказ", "100", real_ts="2026-12-01T10:00:03")
    simulator.record_driver_event("skip", "Пропустил заказ", "101", real_ts="2026-12-01T10:00:04")
    assert [row["speaker"] for row in simulator.logs] == ["driver", "driver"]
    assert [row["action"] for row in simulator.logs] == ["command", "command"]
    assert "Принял заказ" in simulator.export_logs()



def test_load_shift_when_feed_has_no_order_columns(tmp_path):
    make_data(tmp_path)
    feed = pd.read_csv(tmp_path / "feed_snapshots.csv").drop(columns=["order_ids", "pickup_m"])
    feed.to_csv(tmp_path / "feed_snapshots.csv", index=False)
    simulator = ShiftSimulator(data_dir=tmp_path)
    state = simulator.load_shift("10")
    assert state["orders"] == []
    assert state["driverZone"] == 1


def test_voice_accept_and_skip_are_logged_as_driver_actions(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    accepted = simulator.command("бери")
    assert accepted["intent"] == "accept"
    assert accepted["orderId"] is not None
    skipped = simulator.command("пропусти")
    assert skipped["intent"] == "skip"
    actions = [row["action"] for row in simulator.logs if row["speaker"] == "driver"]
    assert actions == ["command", "command"]


def test_log_actions_follow_case_schema(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    simulator.command("только от 300 рублей", real_ts="2026-12-01T10:00:01.123")
    simulator.record_event("info", "Понял. От 300 рублей.", real_ts="2026-12-01T10:00:01.250")
    simulator.record_event("announce", "Заказ 450 рублей.", "101", real_ts="2026-12-01T10:00:02.000")
    simulator.record_event("recommend", "Рекомендую взять.", "101", real_ts="2026-12-01T10:00:02.000")
    allowed = {
        "driver": {"command"},
        "assistant": {"announce", "recommend", "info"}
    }
    assert all(row["action"] in allowed[row["speaker"]] for row in simulator.logs)
    assert simulator.logs[0]["real_ts"] == "2026-12-01T10:00:01.123"
    assert simulator.export_logs().splitlines()[0] == "ts,speaker,order_id,action,bid,text,real_ts"


def test_voice_command_accepts_spoken_numbers_and_region_filter(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    distance = simulator.command("не дальше трёх километров")
    assert distance["intent"] == "filter"
    assert distance["preferences"]["max_pickup_km"] == 3
    region = simulator.command("в область не беру")
    assert region["intent"] == "filter"
    assert region["preferences"]["exclude_to_zone"] == "other"
    bid = simulator.command("поставь четыреста")
    assert bid["intent"] == "bid"
    assert bid["bid"] == 400


def test_ten_demo_command_families_are_recognized(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    cases = [
        ("бери", "accept"),
        ("ставь 400", "bid"),
        ("пропусти", "skip"),
        ("только от 300 рублей", "filter"),
        ("не дальше 3 км", "filter"),
        ("в область не беру", "filter"),
        ("сбрось фильтры", "filter"),
        ("где больше заказов?", "info"),
        ("какая зона?", "info"),
        ("сколько я заработал?", "info")
    ]
    for command, expected in cases:
        result = simulator.command(command)
        assert result["intent"] == expected, command



def test_numeric_ids_match_when_csv_contains_blank_ids(tmp_path):
    make_data(tmp_path)
    orders = pd.read_csv(tmp_path / "orders.csv").astype("object")
    orders.loc[len(orders)] = [pd.NA, pd.NA, pd.NA, pd.NA, pd.NA, pd.NA, pd.NA, pd.NA]
    orders.to_csv(tmp_path / "orders.csv", index=False)
    simulator = ShiftSimulator(data_dir=tmp_path)
    state = simulator.load_shift("10")
    assert [order["id"] for order in state["orders"]] == ["100", "101"]


def test_combined_voice_filter_applies_price_and_pickup_limits(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    result = simulator.command("только от 300 рублей и не дальше 3 км")
    assert result["intent"] == "filter"
    assert result["preferences"]["min_price"] == 300
    assert result["preferences"]["max_pickup_km"] == 3


def test_available_shifts_aggregates_csv_in_chunks(tmp_path, monkeypatch):
    pd.DataFrame([
        {"shift_id": 10, "driver_id": 20, "ts": "2026-12-01 10:00:00"},
        {"shift_id": 10, "driver_id": 20, "ts": "2026-12-01 10:00:05"},
        {"shift_id": 11, "driver_id": 21, "ts": "2026-12-01 11:00:00"},
        {"shift_id": pd.NA, "driver_id": 20, "ts": "2026-12-01 12:00:00"}
    ]).to_csv(tmp_path / "feed_snapshots.csv", index=False)

    original_chunks = ShiftSimulator._chunks

    def one_row_chunks(path, chunksize=100_000, usecols=None):
        yield from pd.read_csv(path, chunksize=1, usecols=usecols)

    monkeypatch.setattr(ShiftSimulator, "_chunks", staticmethod(one_row_chunks))
    simulator = ShiftSimulator(data_dir=tmp_path)
    shifts = simulator.available_shifts()

    assert shifts == [
        {
            "shift_id": "10",
            "driver_id": "20",
            "start": "2026-12-01 10:00:00",
            "end": "2026-12-01 10:00:05",
            "snapshots": 2
        },
        {
            "shift_id": "11",
            "driver_id": "21",
            "start": "2026-12-01 11:00:00",
            "end": "2026-12-01 11:00:00",
            "snapshots": 1
        }
    ]


def test_final_case_csv_schema_without_future_result_columns(tmp_path):
    pd.DataFrame([
        {
            "shift_id": 7001,
            "driver_id": 9001,
            "ts": "2026-12-03 14:00:00",
            "driver_zone": 12,
            "radius_m": 5000,
            "order_ids": "501;502",
            "pickup_m": "700;1200"
        },
        {
            "shift_id": 7001,
            "driver_id": 9001,
            "ts": "2026-12-03 14:00:10",
            "driver_zone": 12,
            "radius_m": 5000,
            "order_ids": "502",
            "pickup_m": "1100"
        }
    ]).to_csv(tmp_path / "feed_snapshots.csv", index=False)

    pd.DataFrame([
        {
            "shift_id": 7001,
            "driver_id": 9001,
            "order_id": 501,
            "sent_ts": "2026-12-03 14:00:02",
            "driver_zone": 12,
            "price": 520,
            "pickup_m": 700,
            "wave": 1
        }
    ]).to_csv(tmp_path / "smart_notifications.csv", index=False)

    pd.DataFrame([
        {
            "order_id": 501,
            "created_ts": "2026-12-03 13:59:58",
            "from_zone": 12,
            "to_zone": 15,
            "trip_distance_m": 6400,
            "trip_duration_s": 960,
            "passenger_price": 520,
            "recommended_price": 500
        },
        {
            "order_id": 502,
            "created_ts": "2026-12-03 13:59:59",
            "from_zone": 12,
            "to_zone": 18,
            "trip_distance_m": 3800,
            "trip_duration_s": 720,
            "passenger_price": 390,
            "recommended_price": 400
        }
    ]).to_csv(tmp_path / "orders.csv", index=False)

    simulator = ShiftSimulator(data_dir=tmp_path)
    state = simulator.load_shift("7001")
    assert state["orders"][0]["id"] == "501"
    assert state["notification"] is None

    state = simulator.advance(2)
    assert state["notification"]["id"] == "501"
    assert state["notification"]["passengerPrice"] == 520
    assert simulator.recommendations(record_events=False)["orders"]


def test_smart_notification_expires_at_six_simulated_seconds(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    simulator.advance(2)
    assert simulator.state()["notification"]["id"] == "100"
    simulator.advance(5)
    assert simulator.state()["notification"]["ttlSeconds"] == 1
    simulator.advance(1)
    assert simulator.state()["notification"] is None


def test_zone_question_returns_historical_zone_recommendation(tmp_path, monkeypatch):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")

    def zone_recommendations(current_zone, hour, top_n=5, current_ts=None):
        assert current_zone == 1
        assert hour == 10
        assert top_n == 1
        assert current_ts == simulator.clock
        return pd.DataFrame([{"zone": 3, "distance_km": 2.4}])

    monkeypatch.setattr("app.simulator.engine.get_zone_recommendations", zone_recommendations)
    result = simulator.command("Где больше заказов?")

    assert result["intent"] == "info"
    assert "зону 3" in result["text"]
    assert "2.4 километра" in result["text"]


def test_latest_notification_is_selected_for_current_driver(tmp_path):
    make_data(tmp_path)
    smart_path = tmp_path / "smart_notifications.csv"
    smart = pd.read_csv(smart_path)
    smart = pd.concat([
        smart,
        pd.DataFrame([
            {
                "shift_id": 10,
                "driver_id": 21,
                "order_id": 101,
                "sent_ts": "2026-12-01 10:00:05",
                "driver_zone": 1,
                "price": 999,
                "pickup_m": 100,
                "wave": 2
            },
            {
                "shift_id": 10,
                "driver_id": 20,
                "order_id": 101,
                "sent_ts": "2026-12-01 10:00:04",
                "driver_zone": 1,
                "price": 330,
                "pickup_m": 200,
                "wave": 2
            }
        ])
    ], ignore_index=True)
    smart.to_csv(smart_path, index=False)

    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    state = simulator.advance(5)

    assert state["notification"]["id"] == "101"
    assert state["notification"]["passengerPrice"] == 330
    assert state["notification"]["driverZone"] == 1


def test_out_of_city_filter_excludes_destinations_outside_known_zones(tmp_path, monkeypatch):
    make_data(tmp_path)
    orders = pd.read_csv(tmp_path / "orders.csv")
    orders.loc[orders["order_id"] == 101, "to_zone"] = 99
    orders.to_csv(tmp_path / "orders.csv", index=False)
    monkeypatch.setattr("app.simulator.engine.stats", pd.DataFrame({"zone": [1, 2, 3]}))

    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    result = simulator.command("в область не беру")
    state = simulator.state()
    outside_order = next(order for order in state["orders"] if order["id"] == "101")

    assert result["intent"] == "filter"
    assert outside_order["filtered"] is True


def test_voice_command_accepts_natural_language_variants(tmp_path, monkeypatch):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")

    assert simulator.command("заказы не ниже трёхсот рублей")["preferences"]["min_price"] == 300
    assert simulator.command("подача не более трёх километров")["preferences"]["max_pickup_km"] == 3
    bid = simulator.command("ставка четыреста")
    assert bid["intent"] == "bid"
    assert bid["bid"] == 400
    assert "зону" in simulator.command("куда сместиться?")["text"]
    assert "зоне" in simulator.command("в какой зоне я нахожусь?")["text"]


def test_price_filter_hides_orders_without_known_price(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.preferences["min_price"] = 300

    assert simulator._filtered({"passengerPrice": None, "pickupM": 500, "toZone": 2})
    assert not simulator._filtered({"passengerPrice": 350, "pickupM": 500, "toZone": 2})
    assert simulator._filtered({"passengerPrice": 250, "pickupM": 500, "toZone": 2})


def test_pickup_filter_hides_orders_without_known_pickup(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.preferences["max_pickup_km"] = 3

    assert simulator._filtered({"passengerPrice": 350, "pickupM": None, "toZone": 2})
    assert not simulator._filtered({"passengerPrice": 350, "pickupM": 2500, "toZone": 2})
    assert simulator._filtered({"passengerPrice": 350, "pickupM": 3500, "toZone": 2})


def test_region_filter_hides_unknown_destination(tmp_path, monkeypatch):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.preferences["exclude_to_zone"] = "other"
    monkeypatch.setattr("app.simulator.engine.stats", pd.DataFrame())

    assert simulator._filtered({"passengerPrice": 350, "pickupM": 500, "toZone": None})
    assert simulator._filtered({"passengerPrice": 350, "pickupM": 500, "toZone": 2})


def test_csv_diagnostics_marks_complete_final_dataset_as_ready(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    report = simulator.diagnostics()

    assert report["ready"] is True
    assert report["recommendations_ready"] is True
    assert all(item["status"] == "success" for item in report["checks"])


def test_csv_diagnostics_allows_missing_optional_smart_file(tmp_path):
    make_data(tmp_path)
    (tmp_path / "smart_notifications.csv").unlink()
    simulator = ShiftSimulator(data_dir=tmp_path)
    report = simulator.diagnostics()

    assert report["ready"] is True
    assert report["recommendations_ready"] is True
    assert any("smart_notifications.csv" in warning for warning in report["warnings"])


def test_invalid_optional_smart_file_does_not_block_shift_load(tmp_path):
    make_data(tmp_path)
    pd.DataFrame([{"order_id": 100}]).to_csv(tmp_path / "smart_notifications.csv", index=False)
    simulator = ShiftSimulator(data_dir=tmp_path)
    report = simulator.diagnostics()

    assert report["ready"] is True
    assert any("smart_notifications.csv" in warning for warning in report["warnings"])
    state = simulator.load_shift("10")
    assert state["notification"] is None
    assert len(state["orders"]) == 2


def test_csv_diagnostics_reports_missing_core_file(tmp_path):
    make_data(tmp_path)
    (tmp_path / "orders.csv").unlink()
    simulator = ShiftSimulator(data_dir=tmp_path)
    report = simulator.diagnostics()

    assert report["ready"] is False
    assert any("orders.csv" in error for error in report["errors"])


def test_csv_diagnostics_warn_when_recommendation_columns_are_missing(tmp_path):
    pd.DataFrame([
        {"shift_id": 10, "driver_id": 20, "ts": "2026-12-01 10:00:00"}
    ]).to_csv(tmp_path / "feed_snapshots.csv", index=False)
    pd.DataFrame([{"order_id": 100}]).to_csv(tmp_path / "orders.csv", index=False)

    diagnostics = ShiftSimulator(data_dir=tmp_path).diagnostics()

    assert diagnostics["ready"] is True
    assert diagnostics["recommendations_ready"] is False
    assert diagnostics["errors"] == []
    assert diagnostics["warnings"]
    assert any("smart_notifications.csv" in warning for warning in diagnostics["warnings"])


def test_csv_diagnostics_reject_when_required_feed_columns_are_missing(tmp_path):
    pd.DataFrame([{"shift_id": 10, "ts": "2026-12-01 10:00:00"}]).to_csv(
        tmp_path / "feed_snapshots.csv", index=False
    )
    pd.DataFrame([{"order_id": 100}]).to_csv(tmp_path / "orders.csv", index=False)

    diagnostics = ShiftSimulator(data_dir=tmp_path).diagnostics()

    assert diagnostics["ready"] is False
    assert any("driver_id" in error for error in diagnostics["errors"])


def test_zone_question_reports_unknown_zone_without_printing_none(tmp_path):
    make_data(tmp_path)
    feed = pd.read_csv(tmp_path / "feed_snapshots.csv")
    feed["driver_zone"] = pd.NA
    feed.to_csv(tmp_path / "feed_snapshots.csv", index=False)

    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    result = simulator.command("Какая зона?")

    assert result["intent"] == "info"
    assert result["text"] == "Не удалось определить вашу текущую зону."


def test_unknown_voice_question_is_marked_for_ai_fallback(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    result = simulator.command("Объясни, почему лучше выбрать этот заказ")
    assert result["needs_ai"] is True


def test_known_voice_command_does_not_call_ai_fallback(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    result = simulator.command("Только от 300 рублей")
    assert result["intent"] == "filter"
    assert result["needs_ai"] is False


def test_unknown_question_without_shift_is_marked_for_ai_fallback(tmp_path):
    simulator = ShiftSimulator(data_dir=tmp_path)
    result = simulator.command("Привет, чем ты можешь помочь?")
    assert result["needs_ai"] is True


def test_exported_log_protects_spreadsheet_formula_cells(tmp_path):
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.record_event("info", "=HYPERLINK(\"https://example.com\",\"click\")")
    assert "'=HYPERLINK" in simulator.export_logs()



def test_load_shift_reuses_persistent_csv_cache(tmp_path, monkeypatch):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    first = simulator.load_shift("10")
    assert (tmp_path / ".drivee_cache").is_dir()

    def unexpected_scan(*args, **kwargs):
        pytest.fail("Повторная загрузка не должна перечитывать исходные CSV чанками")

    monkeypatch.setattr(simulator, "_chunks", unexpected_scan)
    second = simulator.load_shift("10")

    assert second["shiftId"] == first["shiftId"]
    assert [order["id"] for order in second["orders"]] == ["100", "101"]



def test_replayed_ai_command_does_not_duplicate_driver_log(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    simulator.command("Фраза, которую локальный парсер не знает")
    assert len(simulator.logs) == 1

    result = simulator.command("только от 400 рублей", record_event=False)

    assert result["intent"] == "filter"
    assert len(simulator.logs) == 1



def test_completed_trip_is_included_in_backend_shift_summary(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    simulator.advance(120)
    simulator.record_driver_event("accept", "Принял заказ", "100")

    first = simulator.record_trip_completion("100", 370)
    assert first["rides"] == 1
    assert first["earnings"] == 370
    assert first["workMinutes"] == 0

    simulator.record_driver_event("accept", "Принял заказ", "101")
    second = simulator.record_trip_completion("101", 450)
    assert second["rides"] == 2
    assert second["earnings"] == 820
    assert len([row for row in simulator.logs if row["action"] == "trip_complete"]) == 2


def test_trip_completion_requires_active_shift_and_valid_amount(tmp_path):
    simulator = ShiftSimulator(data_dir=tmp_path)
    with pytest.raises(RuntimeError, match="Сначала загрузите смену"):
        simulator.record_trip_completion("100", 300)

    make_data(tmp_path)
    simulator.load_shift("10")
    with pytest.raises(ValueError, match="Некорректная сумма"):
        simulator.record_trip_completion("100", -1)



def test_trip_completion_rejects_unknown_and_duplicate_orders(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")

    with pytest.raises(ValueError, match="не относится"):
        simulator.record_trip_completion("999", 300)
    with pytest.raises(ValueError, match="Сначала примите"):
        simulator.record_trip_completion("100", 300)

    simulator.record_driver_event("accept", "Принял заказ", "100")
    simulator.record_trip_completion("100", 300)
    with pytest.raises(ValueError, match="уже учтена"):
        simulator.record_trip_completion("100", 300)

    summary = simulator.shift_summary()
    assert summary["rides"] == 1
    assert summary["earnings"] == 300


def test_skip_command_removes_order_from_recommendations(tmp_path):
    make_data(tmp_path)
    simulator = ShiftSimulator(data_dir=tmp_path)
    simulator.load_shift("10")
    before = simulator.recommendations(record_events=False)["best"]
    assert before is not None

    result = simulator.command("пропусти")
    assert result["intent"] == "skip"
    after = simulator.recommendations(record_events=False)["best"]
    assert after is None or after["id"] != before["id"]

    state = simulator.state()
    skipped = next(order for order in state["orders"] if order["id"] == before["id"])
    assert skipped["filtered"] is True
    assert skipped["skipped"] is True
