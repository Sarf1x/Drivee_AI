# Развёртывание Drivee AI на Selectel

Инструкция рассчитана на VPS Selectel VDS 4 vCPU / 8 ГБ RAM / 80 ГБ NVMe и Ubuntu 24.04 LTS. По опубликованному тарифу Selectel эта конфигурация стоит около 1 100 ₽/мес.; перед заказом проверьте итоговую цену в личном кабинете, включая дополнительные услуги и налоги.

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

Для предзащиты используйте проверенную ветку исправлений, пока она не влита в main:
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

Объём feed_snapshots.csv около 3,37 ГБ; убедитесь, что перед копированием на диске есть достаточно свободного места для всего набора и резервной копии. Текущая конфигурация с диском 80 ГБ — стартовый вариант, а не гарантия достаточности при росте данных.

## 6. Настроить секреты и домен

Создайте серверный файл настроек:
```bash
cp backend/.env.example backend/.env
nano backend/.env
```

Укажите настоящие значения:
```dotenv
YANDEX_API_KEY=...
YANDEX_FOLDER_ID=...
YANDEX_PROMPT_ID=...
```

Не вставляйте ключи в Git, Dockerfile, команды, публичные логи или переписку.

Создайте корневой файл настроек:
```bash
cp .env.deploy.example .env
nano .env
```

Укажите свой домен и email:
```dotenv
DOMAIN=drivee.example.ru
ACME_EMAIL=admin@example.ru
DRIVE_DATA_PATH=/srv/drivee/data
DRIVEE_AI_RATE_LIMIT=12
```

Файлы .env и backend/.env не коммитить.

## 7. Запустить

Из корня репозитория:
```bash
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 app
docker compose logs --tail=100 caddy
```

Проверить локально на сервере:
```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/api/simulator/diagnostics
```

Затем откройте https://ВАШ-ДОМЕН/. Не используйте IP-адрес как публичный URL: автоматический сертификат Caddy рассчитан на домен.

## 8. Обновить приложение

```bash
git pull
docker compose up -d --build
docker compose ps
```

Перед обновлением сохраните копию каталога /srv/drivee/data и файлов .env.

## Ограничения и проверка перед публичным показом

- VPS не создаётся автоматически этим репозиторием: заказ сервера, домен, DNS и загрузку CSV выполняет владелец аккаунта.
- Не отправляйте API-ключи в чат и не коммитьте .env.
- Веб-приложение использует память процесса для активной смены и логов. Перезапуск контейнера сбросит состояние активной симуляции; постоянное хранение итогов смены требует отдельной реализации.
- Открытие смены сейчас может сканировать большой feed_snapshots.csv чанками. Docker не устраняет эту задержку. До демонстрации нужно отдельно измерить время загрузки смены на сервере и при необходимости построить индекс/предварительную выборку.
- До публичного запуска проверьте авторизацию/ограничение доступа к интерфейсу. Ограничение частоты Yandex AI — не полноценная пользовательская авторизация.
- Проверьте /health, диагностику CSV, загрузку смены, ленту заказов, завершение поездки, доходы и свободный запрос к Yandex AI после развёртывания.
