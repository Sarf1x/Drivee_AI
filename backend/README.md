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

Создайте локальный файл конфигурации командой `cp backend/.env.example backend/.env`. Настоящие значения указываются только в `backend/.env`; сам шаблон `backend/.env.example` оставляйте без секретов. Обязательны `YANDEX_API_KEY` и `YANDEX_FOLDER_ID`. `YANDEX_PROMPT_ID` необязателен: если он пустой, используется `YANDEX_MODEL_URI` или модель по умолчанию `gpt://<folder_id>/yandexgpt/latest`. Файл `backend/.env` игнорируется Git. Проверить подключение без раскрытия ключей можно через `GET /api/assistant/status`.

`DRIVEE_DATA_DIR` задаёт каталог CSV вручную. Без этой переменной сервер автоматически проверяет папку `DriveeAI_data` на рабочем столе, в OneDrive, в каталоге проекта и использует встроенные справочные таблицы, если внешние данные не найдены.

## Данные

Основные файлы симуляции — `feed_snapshots.csv` и `orders.csv`. `smart_notifications.csv` подключается при наличии. `zone_demand.csv` используется для построения статистики спроса, `zone_distances.csv` — для оценки расстояния до зоны. `shifts.csv` служит быстрым каталогом смен. `bids.csv` используется только для медианы прошлых сумм ставок до начала выбранной смены; результат ставок и временные метки завершения поездок не читаются.

Большие файлы читаются частями. При загрузке смены сервер выбирает только необходимые столбцы и записи выбранной смены. После первого чтения выбранная смена, уведомления, заказы и исторические ставки кэшируются в `DRIVEE_DATA_DIR/.drivee_cache` (по умолчанию `.drivee_cache` внутри каталога CSV). Кэш автоматически обновляется при изменении исходного файла. Для быстрого открытия любой смены заранее постройте индекс одной командой: `PYTHONPATH=backend python -m app.prepare_cache` из корня проекта; `shifts.csv` должен находиться рядом с остальными CSV. Неизвестные необязательные поля не приводят к остановке сервера.

## Маршруты

- `GET /health` — состояние сервера.
- `GET /api/dataset/diagnostics` — наличие и структура семи CSV.
- `GET /api/simulator/diagnostics` — готовность симуляции.
- `GET /api/simulator/shifts` — список смен.
- `POST /api/simulator/load` — загрузка выбранной смены.
- `GET /api/simulator/state` — состояние смены.
- `GET /api/simulator/recommendations` — оценка заказов.
- `POST /api/simulator/command` — обработка команды и свободный запрос к Yandex AI.
- `GET /api/assistant/status` — безопасная диагностика конфигурации Yandex AI (без вывода секретов).
- `GET /api/simulator/logs` — журнал действий.

## Тесты

```bash
cd backend
PYTHONPATH=. python -m pytest -q
```
