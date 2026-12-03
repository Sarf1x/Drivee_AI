from pathlib import Path
import codecs
import os

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
DATASET_FILES = (
    "shifts.csv",
    "feed_snapshots.csv",
    "smart_notifications.csv",
    "orders.csv",
    "bids.csv",
    "zone_demand.csv",
    "zone_distances.csv",
)
CORE_FILES = ("feed_snapshots.csv", "orders.csv")


def detect_csv_encoding(path, encodings=("utf-8", "cp1251"), chunk_size=1024 * 1024):
    path = Path(path)
    with path.open("rb") as source:
        prefix = source.read(4)
        if prefix.startswith(codecs.BOM_UTF8):
            return "utf-8-sig"
        if prefix.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE, codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
            raise ValueError(f"Не удалось определить кодировку файла {path.name}")
        size = path.stat().st_size
        offsets = sorted({
            0,
            max(0, size // 2 - chunk_size // 2),
            max(0, size - chunk_size)
        })
        samples = []
        for offset in offsets:
            source.seek(offset)
            sample = source.read(chunk_size)
            if offset:
                sample = sample[4:]
            if offset + len(sample) < size and len(sample) > 4:
                sample = sample[:-4]
            samples.append(sample)

    for encoding in encodings:
        try:
            for sample in samples:
                sample.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Не удалось определить кодировку файла {path.name}")


def _candidate_data_dirs():
    repository_dir = BASE_DIR.parents[1]
    home = Path.home()
    profile = Path(os.getenv("USERPROFILE", str(home))).expanduser()
    candidates = [
        BASE_DIR,
        repository_dir / "DriveeAI_data",
        repository_dir / "data",
        repository_dir,
        Path.cwd() / "DriveeAI_data",
        Path.cwd() / "data",
    ]

    desktop_roots = [profile, home]
    one_drive = os.getenv("OneDrive") or os.getenv("ONEDRIVE")
    if one_drive:
        desktop_roots.insert(0, Path(one_drive).expanduser())

    for root in desktop_roots:
        for desktop_name in ("Desktop", "Рабочий стол"):
            candidates.append(root / desktop_name / "DriveeAI_data")

    unique = []
    seen = set()
    for candidate in candidates:
        resolved = candidate.expanduser().resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(resolved)
    return unique


def get_data_dir():
    configured = os.getenv("DRIVEE_DATA_DIR")
    if configured:
        path = Path(configured).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"Каталог данных из DRIVEE_DATA_DIR не найден: {path}")
        return path

    available = []
    for index, path in enumerate(_candidate_data_dirs()):
        if not path.is_dir():
            continue
        present = {name for name in DATASET_FILES if (path / name).is_file()}
        if not present:
            continue
        has_core = all(name in present for name in CORE_FILES)
        is_external = path != BASE_DIR
        available.append(((int(has_core), int(is_external), len(present), -index), path))

    if available:
        return max(available, key=lambda item: item[0])[1]
    return BASE_DIR


def find_csv(filename):
    path = get_data_dir() / filename
    return path if path.is_file() else None


def load_csv(filename, required_columns=(), optional=False, usecols=None, nrows=None):
    path = find_csv(filename)
    if path is None:
        if optional:
            return pd.DataFrame()
        raise FileNotFoundError(f"Файл данных не найден: {get_data_dir() / filename}")

    encoding = detect_csv_encoding(path)
    frame = pd.read_csv(
        path,
        encoding=encoding,
        low_memory=False,
        usecols=usecols,
        nrows=nrows
    )
    missing = sorted(set(required_columns) - set(frame.columns))
    if missing:
        if optional:
            return pd.DataFrame()
        raise ValueError(
            f"В файле {filename} отсутствуют обязательные столбцы: {', '.join(missing)}"
        )
    return frame


def load_csv_chunks(filename, chunksize=100_000, usecols=None):
    path = find_csv(filename)
    if path is None:
        return
    encoding = detect_csv_encoding(path)
    yield from pd.read_csv(
        path,
        encoding=encoding,
        low_memory=False,
        usecols=usecols,
        chunksize=chunksize
    )
