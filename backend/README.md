# Серверная часть Drivee AI

Сервер построен на FastAPI. Он загружает данные смены, воспроизводит снимки заказов по времени, рассчитывает Drivee Score и предоставляет API для интерфейса.

## Запуск

Используйте корневые файлы `start.bat` (Windows) или `start.command` (macOS). Они создают виртуальное окружение при первом запуске, устанавливают зависимости и запускают сервер вместе с frontend.

Для ручного запуска из корня проекта:

```bash
python -m venv .venv
python -m pip install -r backend/requirements.txt
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## Переменные окружения

Файл `backend/.env` содержит параметры Yandex AI. Шаблон находится в `backend/.env.example`. Ключи и идентификаторы не должны попадать в Git.

`DRIVEE_DATA_DIR` задаёт каталог CSV вручную. Без этой переменной сервер автоматически проверяет папку `DriveeAI_data` на рабочем столе, в OneDrive, в каталоге проекта и использует встроенные справочные таблицы, если внешние данные не найдены.

## Данные

Основные файлы симуляции — `feed_snapshots.csv` и `orders.csv`. `smart_notifications.csv` подключается при наличии. `zone_demand.csv` используется для построения статистики спроса, `zone_distances.csv` — для оценки расстояния до зоны. `shifts.csv` служит быстрым каталогом смен. `bids.csv` используется только для медианы прошлых сумм ставок до начала выбранной смены; результат ставок и временные метки завершения поездок не читаются.

Большие файлы читаются частями. При загрузке смены сервер выбирает только необходимые столбцы и записи выбранной смены. Неизвестные необязательные поля не приводят к остановке сервера.

## Маршруты

- `GET /health` — состояние сервера.
- `GET /api/dataset/diagnostics` — наличие и структура семи CSV.
- `GET /api/simulator/diagnostics` — готовность симуляции.
- `GET /api/simulator/shifts` — список смен.
- `POST /api/simulator/load` — загрузка выбранной смены.
- `GET /api/simulator/state` — состояние смены.
- `GET /api/simulator/recommendations` — оценка заказов.
- `POST /api/simulator/command` — обработка команды и свободный запрос к Yandex AI.
- `GET /api/simulator/logs` — журнал действий.

## Тесты

```bash
cd backend
PYTHONPATH=. python -m pytest -q
```
