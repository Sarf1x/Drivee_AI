from pathlib import Path
import os

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent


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

    errors = []
    for encoding in ("utf-8", "utf-8-sig", "cp1251"):
        try:
            frame = pd.read_csv(
                path,
                encoding=encoding,
                low_memory=False,
                usecols=usecols,
                nrows=nrows
            )
            break
        except UnicodeDecodeError as error:
            errors.append(str(error))
    else:
        raise ValueError(f"Не удалось определить кодировку файла {filename}")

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
    last_error = None
    for encoding in ("utf-8", "utf-8-sig", "cp1251"):
        try:
            yield from pd.read_csv(
                path,
                encoding=encoding,
                low_memory=False,
                usecols=usecols,
                chunksize=chunksize
            )
            return
        except UnicodeDecodeError as error:
            last_error = error
    if last_error:
        raise ValueError(f"Не удалось прочитать файл {filename}") from last_error
