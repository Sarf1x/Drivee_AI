from app.dataset_loader import DatasetLoader


def test_diagnostics_reports_missing_optional_files_and_requires_core_files(tmp_path):
    (tmp_path / "feed_snapshots.csv").write_text(
        "shift_id,driver_id,ts\n1,2,2026-12-01 10:00:00\n",
        encoding="utf-8"
    )
    (tmp_path / "orders.csv").write_text(
        "order_id\n100\n",
        encoding="utf-8"
    )

    result = DatasetLoader(tmp_path).diagnostics()

    assert result["ready_for_simulator"] is True
    assert "smart_notifications.csv" in result["missing_files"]
    assert "bids.csv" in result["missing_files"]


def test_diagnostics_detects_missing_required_columns(tmp_path):
    (tmp_path / "feed_snapshots.csv").write_text(
        "shift_id,ts\n1,2026-12-01 10:00:00\n",
        encoding="utf-8"
    )
    (tmp_path / "orders.csv").write_text("order_id\n100\n", encoding="utf-8")

    result = DatasetLoader(tmp_path).diagnostics()

    assert result["ready_for_simulator"] is False
    feed = next(item for item in result["files"] if item["file"] == "feed_snapshots.csv")
    assert feed["missing_required_columns"] == ["driver_id"]


def test_iter_chunks_reads_large_csv_in_parts(tmp_path):
    path = tmp_path / "zone_demand.csv"
    path.write_text(
        "zone,orders\n1,10\n2,20\n3,30\n",
        encoding="utf-8"
    )

    chunks = list(DatasetLoader(tmp_path, chunksize=2).iter_chunks("zone_demand.csv"))

    assert [len(chunk) for chunk in chunks] == [2, 1]
    assert sum(len(chunk) for chunk in chunks) == 3


def test_unknown_file_is_rejected(tmp_path):
    loader = DatasetLoader(tmp_path)

    try:
        loader.inspect_file("unknown.csv")
    except ValueError as error:
        assert "Неизвестный CSV-файл" in str(error)
    else:
        raise AssertionError("Ожидалась ошибка для неизвестного файла")
