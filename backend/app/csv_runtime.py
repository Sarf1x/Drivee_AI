from pathlib import Path
import codecs
import os

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent


def detect_csv_encoding(path, encodings=("utf-8", "cp1251"), chunk_size=1024 * 1024):
    with Path(path).open("rb") as source:
        prefix = source.read(4)
        if prefix.startswith(codecs.BOM_UTF8):
            return "utf-8-sig"
        if prefix.startswith(codecs.BOM_UTF16_LE) or prefix.startswith(codecs.BOM_UTF16_BE) or prefix.startswith(codecs.BOM_UTF32_LE) or prefix.startswith(codecs.BOM_UTF32_BE):
            raise ValueError(f"Не удалось определить кодировку файла {Path(path).name}")
    for encoding in encodings:
        decoder = codecs.getincrementaldecoder(encoding)()
        try:
            with Path(path).open("rb") as source:
                while chunk := source.read(chunk_size):
                    decoder.decode(chunk, final=False)
                decoder.decode(b"", final=True)
            return encoding
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Не удалось определить кодировку файла {Path(path).name}")


def get_data_dir():
    configured = os.getenv("DRIVEE_DATA_DIR")
    if configured:
        path = Path(configured).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"Каталог данных не найден: {path}")
        return path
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
