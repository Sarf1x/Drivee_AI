# Развёртывание Drivee AI на Selectel

Инструкция рассчитана на VPS Selectel VDS **4 vCPU / 8 ГБ RAM / 80 ГБ NVMe** и Ubuntu 24.04 LTS. Это рекомендуемая стартовая конфигурация для текущего Compose-профиля: контейнеру приложения разрешено использовать до 6 ГБ RAM и 3,5 vCPU, поэтому сервер 2 vCPU / 4 ГБ RAM будет слишком тесным. По опубликованному тарифу Selectel эта конфигурация стоит около 1 100 ₽/мес.; перед заказом проверьте итоговую цену в личном кабинете, включая дополнительные услуги и налоги.

Диск 80 ГБ — стартовый ориентир, а не гарантия на весь срок эксплуатации: один `feed_snapshots.csv` занимает около 3,37 ГБ, кроме него нужны остальные CSV, кэш, Docker-образы и место для резервных копий. Если полный набор данных и бэкапы не помещаются с запасом, выбирайте больший диск.

## 1. Создать сервер

В панели Selectel создайте VPS/VDS:
- конфигурация: 4 vCPU, 8 ГБ RAM, 80 ГБ NVMe;
- ОС: Ubuntu 24.04 LTS;
- публичный IPv4;
- SSH-ключ вместо парольного входа, если доступно.

Не открывайте порт 8000 в интернет. Публичными должны быть только 80/443 для сайта и 22 для SSH (лучше ограничить SSH своим IP).

## 2. Подготовить DNS

Купите или используйте свой домен. Создайте DNS-запись A:
- имя: выбранный поддомен, например drivee.example.ru;
- значение: публичный IPv4 сервера.

Дождитесь обновления DNS. Caddy автоматически запросит TLS-сертификат, когда домен указывает на сервер и порты 80/443 доступны.

## 3. Подготовить сервер

Подключитесь по SSH и выполните:

```bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y git curl ca-certificates ufw
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw enable
```

Установите Docker Engine и Compose plugin по официальной инструкции Docker для Ubuntu:
https://docs.docker.com/engine/install/ubuntu/

Проверьте:
```bash
docker --version
docker compose version
```

## 4. Получить проект

Клонируйте репозиторий и перейдите в каталог:
```bash
git clone https://github.com/Sarf1x/Drivee_AI.git
cd Drivee_AI
```

Для первичного тестирования используйте проверенную ветку исправлений, пока она не влита в main:
```bash
git fetch origin
git checkout fix/simulator-filters-income-voice
git pull
```

## 5. Разместить CSV отдельно от Git

Создайте каталог данных:
```bash
sudo mkdir -p /srv/drivee/data
sudo chown -R "$USER":"$USER" /srv/drivee
```

Скопируйте туда CSV-файлы с локального компьютера через SCP/SFTP. Не загружайте CSV в GitHub и не помещайте их внутрь Docker-образа. В каталоге должны находиться файлы из набора данных, в частности:
- feed_snapshots.csv
- orders.csv
- shifts.csv
- smart_notifications.csv
- bids.csv
- zone_demand.csv
- zone_distances.csv

Объём feed_snapshots.csv около 3,37 ГБ; убедитесь, что перед копированием на диске есть достаточно свободного места для всего набора и резервной копии.

## 6. Настроить секреты и домен

Создайте серверный файл настроек ИИ (это отдельный файл от корневого `.env`):
```bash
cp backend/.env.example backend/.env
nano backend/.env
```

В `backend/.env` укажите `YANDEX_API_KEY` и `YANDEX_FOLDER_ID`. `YANDEX_PROMPT_ID` можно оставить пустым: тогда приложение использует `YANDEX_MODEL_URI` или `gpt://<folder_id>/yandexgpt-5.1`. Не переименовывайте шаблон — копируйте его, чтобы он оставался в репозитории.

Укажите настоящие значения:
```dotenv
YANDEX_API_KEY=...
YANDEX_FOLDER_ID=...
YANDEX_PROMPT_ID=...
```

Не вставляйте ключи в Git, Dockerfile, команды, публичные логи или переписку.

Отдельно создайте корневой `.env` только для параметров Docker Compose и домена:
```bash
cp .env.deploy.example .env
nano .env
```

В корневом `.env` не размещайте токен Yandex AI. Ключ и Folder ID находятся только в `backend/.env`.

Укажите свой домен и каталог данных:
```dotenv
DOMAIN=drivee.example.ru
DRIVE_DATA_PATH=/srv/drivee/data
DRIVEE_AI_RATE_LIMIT=12
```

Файлы .env и backend/.env не коммитить.

## 7. Проверить конфигурацию перед запуском

Из корня репозитория выполните:
```bash
bash scripts/preflight_selectel.sh
```

Скрипт проверит наличие Docker Compose, обоих файлов настроек, обязательных CSV (`feed_snapshots.csv` и `orders.csv`), свободное место на диске и корректность Compose-конфигурации. Значения секретов не выводятся. По умолчанию он требует не менее 10 ГБ свободного места; если вы проверили объём данных и резервного копирования и осознанно допускаете меньший запас, порог можно изменить через `MIN_FREE_GB`.

## 8. Запустить

Из корня репозитория:
```bash
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 app
docker compose logs --tail=100 caddy
```

Проверить локально на сервере:
```bash
docker compose exec -T app python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health').read().decode())"
curl -fsS https://ВАШ-ДОМЕН/api/simulator/diagnostics
```

Затем откройте https://ВАШ-ДОМЕН/. Не используйте IP-адрес как публичный URL: автоматический сертификат Caddy рассчитан на домен.

## 9. Автоматический деплой из GitHub

В репозитории добавлен workflow `.github/workflows/deploy-selectel.yml`. Он развёртывает только `main` (или запускается вручную через GitHub Actions) и использует SSH с закреплённым host key.

Подготовьте на VPS отдельного пользователя для деплоя (например, `deploy`), добавьте его в группу `docker`, создайте каталог `/opt/Drivee_AI`, клонируйте туда репозиторий и настройте для него доступ на чтение. Не используйте root для SSH-деплоя без необходимости.

В GitHub откройте **Settings → Secrets and variables → Actions → New repository secret** и добавьте:

| Secret | Значение |
|---|---|
| `VPS_HOST` | публичный IPv4 или DNS-имя сервера |
| `VPS_USER` | пользователь SSH, например `deploy` |
| `VPS_SSH_KEY` | приватная часть отдельного SSH-ключа деплоя |
| `VPS_KNOWN_HOSTS` | проверенная строка host key сервера |

Получить host key можно командой `ssh-keyscan -H <IP_СЕРВЕРА>`. Сверьте fingerprint с панелью VPS или другим доверенным каналом до сохранения результата в GitHub Secret. Не отключайте `StrictHostKeyChecking`.

До запуска workflow на сервере должны существовать:
- `/opt/Drivee_AI/.env` — домен и параметры Compose;
- `/opt/Drivee_AI/backend/.env` — секреты Yandex AI;
- `/srv/drivee/data` — CSV и постоянный кэш.

Убедитесь, что SSH-пользователь может выполнять `docker compose` и обновлять репозиторий. После добавления secrets workflow запустится при push в `main`; для первого запуска используйте **Actions → Deploy Drivee AI to Selectel VPS → Run workflow** после слияния workflow в `main`.

Workflow проверяет `/health` после пересборки. При ошибке проверьте логи job в GitHub Actions и `docker compose logs --tail=100 app` на сервере.

## 10. Ручное обновление приложения

```bash
cd /opt/Drivee_AI
git fetch origin
git checkout main
git pull --ff-only
docker compose up -d --build --remove-orphans
docker compose ps
```

Перед обновлением сохраните копию каталога `/srv/drivee/data` и файлов `.env`.


## Защита загрузки CSV

В `backend/.env` задайте уникальный длинный `DRIVEE_UPLOAD_TOKEN`. Интерфейс загрузки CSV требует этот токен; endpoint не принимает файлы без него. Передавайте его только по HTTPS и не помещайте в GitHub Secrets/репозиторий как открытый текст.
