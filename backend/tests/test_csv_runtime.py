from app.simulator import ShiftSimulator
from app.csv_runtime import detect_csv_encoding
from app import csv_runtime
import pytest


def test_cp1251_file_is_detected_before_chunk_iteration(tmp_path):
    path = tmp_path / "feed_snapshots.csv"
    rows = ["shift_id,driver_id,ts,note"]
    rows.extend(f"1,2,2026-12-01 10:00:{index:02d},водитель" for index in range(8))
    path.write_bytes("\n".join(rows).encode("cp1251"))

    assert detect_csv_encoding(path) == "cp1251"
    chunks = list(ShiftSimulator._chunks(path, chunksize=2))
    combined = [value for chunk in chunks for value in chunk["note"].tolist()]

    assert len(combined) == 8
    assert combined == ["водитель"] * 8


def test_utf8_bom_is_detected(tmp_path):
    path = tmp_path / "orders.csv"
    path.write_text("order_id,город\n1,Якутск\n", encoding="utf-8-sig")

    assert detect_csv_encoding(path) == "utf-8-sig"


def test_non_utf8_file_falls_back_to_windows_encoding(tmp_path):
    path = tmp_path / "legacy.csv"
    path.write_bytes("название\nводитель\n".encode("cp1251"))

    assert detect_csv_encoding(path) == "cp1251"



def test_get_data_dir_discovers_desktop_dataset(tmp_path, monkeypatch):
    home = tmp_path / "home"
    data_dir = home / "Desktop" / "DriveeAI_data"
    data_dir.mkdir(parents=True)
    (data_dir / "feed_snapshots.csv").write_text("shift_id,driver_id,ts\n", encoding="utf-8")
    (data_dir / "orders.csv").write_text("order_id\n", encoding="utf-8")
    bundled = tmp_path / "repo" / "backend" / "app"
    bundled.mkdir(parents=True)

    monkeypatch.delenv("DRIVEE_DATA_DIR", raising=False)
    monkeypatch.delenv("USERPROFILE", raising=False)
    monkeypatch.delenv("OneDrive", raising=False)
    monkeypatch.setattr(csv_runtime.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(csv_runtime, "BASE_DIR", bundled)

    assert csv_runtime.get_data_dir() == data_dir.resolve()


def test_explicit_missing_data_dir_has_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("DRIVEE_DATA_DIR", str(tmp_path / "missing"))
    with pytest.raises(FileNotFoundError, match="DRIVEE_DATA_DIR"):
        csv_runtime.get_data_dir()
