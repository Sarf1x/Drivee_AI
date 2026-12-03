from app.simulator import ShiftSimulator
from app.csv_runtime import detect_csv_encoding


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


def test_invalid_csv_encoding_has_clear_error(tmp_path):
    path = tmp_path / "broken.csv"
    path.write_bytes(b"\xff\xfe\xfa\xfb")

    try:
        detect_csv_encoding(path)
    except ValueError as error:
        assert "Не удалось определить кодировку" in str(error)
    else:
        raise AssertionError("Ожидалась ошибка кодировки")
