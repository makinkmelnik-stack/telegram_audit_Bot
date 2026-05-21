# ShopAuditBot

> Telegram SaaS-бот для автоматичного аудиту товарних карток інтернет-магазинів.  
> Знаходить помилки в описах, цінах, зображеннях та SEO — прямо в Telegram.

---

## Зміст

1. [Про проєкт](#про-проєкт)
2. [Можливості](#можливості)
3. [Технологічний стек](#технологічний-стек)
4. [Структура папок](#структура-папок)
5. [Встановлення](#встановлення)
6. [Налаштування .env](#налаштування-env)
7. [Запуск](#запуск)
8. [API-ендпойнти](#api-ендпойнти)
9. [Приклади використання](#приклади-використання)
10. [Типові помилки та їх вирішення](#типові-помилки-та-їх-вирішення)
11. [Плани розвитку](#плани-розвитку)

---

## Про проєкт

**ShopAuditBot** — це Telegram-бот, який автоматично перевіряє товарні картки вашого інтернет-магазину і знаходить проблеми, що знижують конверсію та видимість у пошуку.

**Як це працює:**

```
Ви додаєте магазин → Бот читає sitemap.xml → Обходить усі сторінки товарів
→ Перевіряє кожну картку за 8 критеріями → Надсилає звіт у Telegram
```

**Для кого:**
- Власники інтернет-магазинів
- SEO-спеціалісти
- Контент-менеджери
- Маркетингові агенції

---

## Можливості

### Аудит каталогу
| Перевірка | Що шукає |
|-----------|----------|
| **Відсутня ціна** | Товари без ціни або з нульовою вартістю |
| **Відсутнє зображення** | Картки без жодного фото |
| **Битий URL зображення** | Фото з посиланнями, що повертають 404 |
| **Коротий опис** | Описи коротші за налаштований мінімум (за замовчуванням 50 символів) |
| **Дублі заголовків** | Різні товари з однаковою назвою |
| **Довжина заголовка** | Заголовки, що виходять за SEO-рамки (10–120 символів) |
| **Відсутній meta-опис** | Сторінки без `<meta name="description">` |
| **Відсутній schema.org** | Товари без структурованих даних `Product` |

### Звіти
- Огляд з кількістю проблем по категоріях
- Посторінковий перегляд кожної категорії помилок
- Детальна картка проблеми (посилання на товар, опис, статус)
- Встановлення статусів: `виправлено`, `ігнорувати`, `відкрити знову`
- Порівняння з попереднім аудитом (дельта: нові / виправлені проблеми)
- Експорт у CSV-файл

### Підписки та оплата
- **Free** — 1 магазин, до 500 товарів, 5 аудитів/міс
- **Pro** — 10 магазинів, до 50 000 товарів, безлімітно, розклад (450 грн/міс або $10/mo)
- **Agency** — 50 магазинів, до 500 000 товарів, командний доступ (1 300 грн/міс або $30/mo)

Підтримувані способи оплати: **YuKassa**, **Stripe**, **Telegram Stars**

### Автоматизація
- Планування аудитів за розкладом (cron-вирази для Pro/Agency)
- Автоматичне сповіщення після завершення аудиту
- Celery Beat: кожні 15 хв перевіряє заплановані аудити, кожні 6 год — завершує прострочені підписки

### Адмін-панель
- React SPA за адресою `/admin`
- Статистика: користувачі, магазини, аудити, виручка
- Управління користувачами (бан, зміна ролі)
- Перегляд магазинів, аудитів, підписок

---

## Технологічний стек

| Шар | Технологія | Версія |
|-----|------------|--------|
| **Telegram-бот** | aiogram | 3.13 |
| **Web API + webhooks** | FastAPI + uvicorn | 0.115 / 0.32 |
| **База даних** | PostgreSQL + asyncpg | 15 / 0.30 |
| **ORM + міграції** | SQLAlchemy + Alembic | 2.0 / 1.14 |
| **Кеш + черга** | Redis | 7 |
| **Фонові задачі** | Celery + Celery Beat | 5.4 |
| **Парсинг HTML** | selectolax | 0.3 |
| **Парсинг XML/sitemap** | lxml | 5.3 |
| **HTTP-клієнт** | httpx | 0.27 |
| **Налаштування** | pydantic-settings | 2.6 |
| **Логування** | structlog | 24.4 |
| **Безпека** | python-jose + passlib | — |
| **Адмін-панель** | React 18 + Vite + Tailwind | — |
| **Reverse proxy** | Nginx | — |
| **Контейнеризація** | Docker + Docker Compose | — |
| **CI/CD** | GitHub Actions | — |

---

## Структура папок

```
telegram_audit_Bot/
│
├── src/                          # Весь Python-код
│   ├── api/                      # REST API (FastAPI)
│   │   ├── main.py               # Точка входу FastAPI-застосунку
│   │   ├── deps.py               # Dependency injection (сесія, JWT)
│   │   ├── routers/
│   │   │   ├── admin.py          # CRUD-ендпойнти адмін-панелі
│   │   │   ├── auth.py           # POST /api/auth/login
│   │   │   └── webhooks.py       # POST /api/webhooks/yukassa|stripe
│   │   └── schemas/
│   │       └── admin.py          # Pydantic-схеми відповідей
│   │
│   ├── audit/                    # Рушій аудиту
│   │   ├── engine.py             # AuditEngine — запускає всі перевірки
│   │   └── checks/               # 8 перевірок (кожна в окремому файлі)
│   │       ├── base.py           # BaseCheck, AuditIssue
│   │       ├── no_price.py
│   │       ├── missing_image.py
│   │       ├── broken_image_link.py
│   │       ├── short_description.py
│   │       ├── duplicate_title.py
│   │       ├── title_length.py
│   │       ├── missing_meta.py
│   │       └── missing_schema_org.py
│   │
│   ├── bot/                      # Telegram-бот (aiogram)
│   │   ├── main.py               # Запуск бота (polling або webhook)
│   │   ├── setup.py              # Реєстрація роутерів та middleware
│   │   ├── handlers/             # Обробники команд та callback-ів
│   │   │   ├── start.py          # /start — реєстрація/привітання
│   │   │   ├── menu.py           # Головне меню
│   │   │   ├── stores.py         # Управління магазинами
│   │   │   ├── reports.py        # Перегляд звітів
│   │   │   ├── subscription.py   # Підписки та оплата
│   │   │   ├── settings.py       # Налаштування акаунту
│   │   │   └── help.py           # /help
│   │   ├── keyboards/            # InlineKeyboard та ReplyKeyboard
│   │   ├── middlewares/          # Auth, throttling, i18n
│   │   ├── filters/              # is_admin, subscription checks
│   │   └── states/               # FSM-стани (aiogram FSM)
│   │
│   ├── core/
│   │   ├── config.py             # Усі налаштування через pydantic-settings
│   │   ├── limits.py             # Ліміти тарифів (Free/Pro/Agency)
│   │   └── security.py           # JWT, хешування паролів
│   │
│   ├── db/
│   │   ├── base.py               # Базовий клас моделі
│   │   ├── session.py            # AsyncSessionFactory
│   │   └── models/               # SQLAlchemy-моделі
│   │       ├── user.py           # User (telegram_id, role, is_banned)
│   │       ├── store.py          # Store (url, sitemap_url, schedule)
│   │       ├── audit.py          # Audit (status, counts)
│   │       ├── issue.py          # Issue (type, message, status)
│   │       ├── product.py        # Product (url, title, price, images...)
│   │       ├── audit_rule.py     # AuditRule (увімкнути/вимкнути перевірку)
│   │       ├── subscription.py   # Subscription (plan, period_end)
│   │       └── notification_log.py
│   │
│   ├── parser/                   # Crawling та екстракція даних
│   │   ├── runner.py             # Головний оркестратор парсингу
│   │   ├── crawler.py            # Async HTTP-обходчик
│   │   ├── sitemap.py            # Парсинг sitemap.xml / sitemap index
│   │   ├── robots.py             # Перевірка robots.txt
│   │   └── extractors/
│   │       ├── product.py        # Головний екстрактор (пріоритет: schema.org > OG > HTML)
│   │       ├── schema_org.py     # JSON-LD та мікродані
│   │       ├── opengraph.py      # Open Graph теги
│   │       └── base.py           # ParsedProduct dataclass
│   │
│   ├── services/                 # Бізнес-логіка
│   │   ├── user_service.py       # Реєстрація / upsert користувача
│   │   ├── store_service.py      # CRUD магазинів, правила аудиту
│   │   ├── audit_service.py      # Створення аудиту, підрахунок проблем
│   │   ├── subscription_service.py # Активація підписки, перевірка статусу
│   │   ├── payment_service.py    # YuKassa / Stripe / Stars інтеграції
│   │   └── url_validator.py      # Валідація URL магазину
│   │
│   ├── tasks/                    # Celery-задачі
│   │   ├── celery_app.py         # Конфігурація Celery + Beat-розклад
│   │   ├── audit_task.py         # run_audit_task — повний pipeline аудиту
│   │   ├── scheduler.py          # dispatch_scheduled_audits
│   │   └── expire_subscriptions.py # Завершення прострочених підписок
│   │
│   └── utils/
│       ├── report_formatter.py   # Форматування тексту звітів
│       ├── delta_report.py       # Порівняння двох аудитів
│       ├── csv_export.py         # Генерація CSV-файлу
│       ├── text_formatting.py    # HTML-утиліти для Telegram
│       └── pagination.py         # Логіка пагінації
│
├── admin/                        # React-адмін-панель
│   ├── src/
│   │   ├── pages/                # Dashboard, Users, Stores, Audits, Subscriptions
│   │   └── api/client.js         # Axios-клієнт з JWT
│   └── package.json
│
├── alembic/                      # Міграції БД
│   └── versions/
│       └── 20260520_0001_initial_schema.py
│
├── tests/
│   ├── unit/                     # Юніт-тести (без БД)
│   │   ├── test_audit_checks.py
│   │   ├── test_extractors.py
│   │   ├── test_price_parsing.py
│   │   ├── test_scheduler.py
│   │   └── test_formatters.py
│   ├── integration/              # Інтеграційні тести (реальна PostgreSQL)
│   │   └── test_api.py
│   └── conftest.py
│
├── nginx/
│   └── conf.d/shopauditbot.conf  # Nginx конфіг із SSL та proxy
│
├── scripts/
│   └── deploy.sh                 # Автоматичний деплой-скрипт
│
├── .github/
│   └── workflows/
│       ├── ci.yml                # Lint → unit tests → integration tests → build
│       └── deploy.yml            # Деплой на сервер після merge в main
│
├── Dockerfile                    # Multi-stage образ (python:3.11-slim)
├── docker-compose.yml            # Dev-середовище
├── docker-compose.prod.yml       # Продакшн із nginx та certbot
├── Makefile                      # Зручні команди розробника
├── pyproject.toml                # Залежності та налаштування інструментів
├── alembic.ini
└── .env.example                  # Шаблон змінних середовища
```

---

## Встановлення

### Що потрібно встановити заздалегідь

| Інструмент | Навіщо | Посилання |
|------------|--------|-----------|
| **Docker Desktop** | Запускає всі сервіси в контейнерах | [docker.com](https://www.docker.com/products/docker-desktop/) |
| **Git** | Клонування репозиторію | [git-scm.com](https://git-scm.com/) |
| **@BotFather** у Telegram | Отримати токен бота | Відкрийте Telegram → знайдіть @BotFather |

> **Для Windows:** переконайтесь, що Docker Desktop запущено і у налаштуваннях увімкнено WSL 2.

### Крок 1 — Клонувати репозиторій

```bash
git clone https://github.com/your-username/telegram_audit_Bot.git
cd telegram_audit_Bot
```

### Крок 2 — Створити файл налаштувань

```bash
cp .env.example .env
```

Відкрийте `.env` у будь-якому редакторі (Notepad, VS Code) і заповніть мінімально необхідні поля:

```env
BOT_TOKEN=ваш_токен_від_BotFather
POSTGRES_PASSWORD=придумайте_складний_пароль
JWT_SECRET_KEY=будь_який_рядок_32_символи
ADMIN_PASSWORD=пароль_для_адмін_панелі
```

> Детальний опис усіх змінних — у розділі [Налаштування .env](#налаштування-env).

### Крок 3 — Зібрати та запустити Docker-контейнери

```bash
docker-compose up -d --build
```

Ця команда запустить 6 контейнерів:
- `postgres` — база даних
- `redis` — кеш і брокер черги
- `bot` — Telegram-бот
- `api` — FastAPI сервер (порт 8000)
- `celery_worker` — фонові задачі
- `celery_beat` — планувальник

### Крок 4 — Застосувати міграції бази даних

```bash
make migrate
# або без make:
docker-compose run --rm migrate
```

### Крок 5 — Перевірити, що все працює

```bash
# Переглянути логи всіх сервісів
docker-compose logs -f

# Або тільки бота
docker-compose logs -f bot
```

Відкрийте бот у Telegram і надішліть `/start`. Якщо бот відповів — все працює!

---

## Налаштування .env

Файл `.env` — це головний файл конфігурації. Нижче описано кожну змінну.

### Telegram

```env
# Токен бота — отримайте у @BotFather командою /newbot
BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrSTUvwxYZ

# Секрет для перевірки Telegram webhook-запитів
# Придумайте будь-який рядок (32+ символи)
# Потрібен лише для продакшн-режиму з webhook
TELEGRAM_WEBHOOK_SECRET=your_random_secret_here

# Ваш домен для продакшн webhook (без слеша в кінці)
# Залиште порожнім для локальної розробки (буде polling)
WEBHOOK_BASE_URL=https://yourdomain.com
```

### База даних PostgreSQL

```env
POSTGRES_HOST=postgres          # ім'я контейнера (не змінювати для Docker)
POSTGRES_PORT=5432
POSTGRES_DB=shopauditbot
POSTGRES_USER=shopauditbot
POSTGRES_PASSWORD=strong_password_here   # обов'язково змініть!
```

### Redis

```env
REDIS_HOST=redis                # ім'я контейнера (не змінювати для Docker)
REDIS_PORT=6379
REDIS_PASSWORD=                 # залиште порожнім для локальної розробки
REDIS_DB=0
```

### Адмін-панель та безпека

```env
# Генерація секрету: openssl rand -hex 32
JWT_SECRET_KEY=your_jwt_secret_key_here

# Логін і пароль для входу в адмін-панель /admin
ADMIN_USERNAME=admin
ADMIN_PASSWORD=change_this_password      # обов'язково змініть!
```

### Платежі (необов'язково для тесту)

```env
# ЮKassa — для прийому платежів з Росії/СНД
# Реєстрація: kassa.yandex.ru
YUKASSA_SHOP_ID=
YUKASSA_SECRET_KEY=

# Stripe — для міжнародних платежів
# Реєстрація: stripe.com → Dashboard → Developers → API keys
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...

# Telegram Stars — провайдер-токен від @BotFather
TG_STARS_PROVIDER_TOKEN=
```

> **Якщо платежі не налаштовані:** бот запуститься, але кнопки оплати повертатимуть помилку. Для тестування функціоналу без оплати — підключіть Stripe у тестовому режимі (ключі `sk_test_...`).

### Налаштування парсера

```env
APP_ENV=development             # development | production
DEBUG=true
LOG_LEVEL=INFO                  # DEBUG | INFO | WARNING | ERROR

# Швидкість обходу — кількість запитів на секунду на домен
PARSER_RATE_LIMIT=1

# Таймаут одного запиту (секунди)
PARSER_TIMEOUT=10

# Sentry для моніторингу помилок у продакшн (необов'язково)
SENTRY_DSN=
```

---

## Запуск

### Локальна розробка

```bash
# Запустити всі сервіси
make up
# або: docker-compose up -d

# Переглядати логи в реальному часі
make logs
# або: docker-compose logs -f

# Зупинити всі сервіси
make down
```

### Корисні команди для розробки

```bash
# Запустити тести
make test

# Перевірка коду linter-ом
make lint

# Автоформатування коду
make format

# Відкрити Python-консоль всередині контейнера
make shell

# Створити нову міграцію БД
make makemigration msg="add new column"

# Застосувати всі міграції
make migrate
```

### Продакшн-деплой

**Передумови:**
- VPS/сервер з Docker
- Домен, спрямований на IP сервера
- SSH-доступ до сервера

```bash
# 1. Скопіюйте файли на сервер (перший раз)
scp -r . user@yourserver.com:/opt/shopauditbot

# 2. На сервері — отримайте SSL-сертифікат (Let's Encrypt)
docker-compose -f docker-compose.prod.yml run --rm certbot \
  certonly --webroot -w /var/www/certbot \
  -d yourdomain.com --email your@email.com --agree-tos --non-interactive

# 3. Запустіть продакшн-сервіси
docker-compose -f docker-compose.prod.yml up -d

# 4. Застосуйте міграції
docker-compose -f docker-compose.prod.yml run --rm migrate

# 5. Зареєструйте webhook у Telegram
curl -X POST "https://api.telegram.org/bot<BOT_TOKEN>/setWebhook" \
  -d "url=https://yourdomain.com/api/telegram/webhook" \
  -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>"

# 6. Перевірте здоров'я сервісу
curl https://yourdomain.com/api/health
# → {"status":"ok"}
```

**Автоматичний деплой через GitHub Actions:**  
Після налаштування секретів у репозиторії (`DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY` тощо) кожен push у гілку `main` автоматично деплоїть нову версію.

---

## API-ендпойнти

Усі ендпойнти доступні за адресою `http://localhost:8000` (dev) або `https://yourdomain.com` (prod).  
Інтерактивна документація: **`/docs`** (Swagger UI).

### Публічні ендпойнти

| Метод | Шлях | Опис |
|-------|------|------|
| `GET` | `/api/health` | Перевірка стану сервісу |
| `POST` | `/api/auth/login` | Отримати JWT-токен для адмін-панелі |
| `POST` | `/api/telegram/webhook` | Webhook для Telegram (aiogram) |
| `POST` | `/api/webhooks/yukassa` | Webhook від YuKassa (payment.succeeded) |
| `POST` | `/api/webhooks/stripe` | Webhook від Stripe (checkout.session.completed) |

### Захищені ендпойнти (потрібен JWT)

Передайте токен у заголовку: `Authorization: Bearer <token>`

#### Статистика

| Метод | Шлях | Опис |
|-------|------|------|
| `GET` | `/api/admin/stats` | Загальна статистика (користувачі, магазини, виручка) |

#### Користувачі

| Метод | Шлях | Параметри | Опис |
|-------|------|-----------|------|
| `GET` | `/api/admin/users` | `page`, `per_page`, `search`, `role`, `is_banned` | Список користувачів |
| `GET` | `/api/admin/users/{id}` | — | Один користувач |
| `PATCH` | `/api/admin/users/{id}` | `role`, `is_banned` | Оновити роль або бан |

#### Магазини

| Метод | Шлях | Параметри | Опис |
|-------|------|-----------|------|
| `GET` | `/api/admin/stores` | `page`, `per_page`, `user_id`, `is_active` | Список магазинів |
| `GET` | `/api/admin/stores/{id}` | — | Один магазин |
| `DELETE` | `/api/admin/stores/{id}` | — | Видалити магазин |

#### Аудити

| Метод | Шлях | Параметри | Опис |
|-------|------|-----------|------|
| `GET` | `/api/admin/audits` | `page`, `per_page`, `store_id`, `user_id`, `status` | Список аудитів |
| `GET` | `/api/admin/audits/{id}` | — | Один аудит |

#### Підписки

| Метод | Шлях | Параметри | Опис |
|-------|------|-----------|------|
| `GET` | `/api/admin/subscriptions` | `page`, `per_page`, `status`, `plan` | Список підписок |

### Приклад авторизації та запиту

```bash
# 1. Отримати токен
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=admin&password=your_admin_password" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# 2. Використати токен
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/admin/stats
```

---

## Приклади використання

### Сценарій 1 — Перший аудит магазину

```
1. Відкрийте бот у Telegram → /start
2. Натисніть "➕ Додати магазин"
3. Введіть назву магазину (наприклад: "Мій магазин")
4. Введіть URL (наприклад: https://myshop.com)
5. Введіть URL sitemap (наприклад: https://myshop.com/sitemap.xml)
   [або натисніть "Пропустити" — бот знайде sitemap автоматично]
6. Натисніть "▶️ Запустити аудит"
7. Очікуйте — бот надішле прогрес і результат у чат
```

### Сценарій 2 — Перегляд та виправлення проблем

```
В отриманому звіті:
• Натисніть на категорію (наприклад "⚠️ Відсутня ціна (12)")
• Перегляньте список товарів зі сторінкою
• Натисніть на товар для деталей
• Після виправлення у магазині — натисніть "✅ Позначити виправленим"
• Або "🙈 Ігнорувати" якщо проблема неактуальна
```

### Сценарій 3 — Налаштування автозапуску аудиту (Pro/Agency)

```
1. Відкрийте список магазинів → виберіть магазин → "⚙️ Налаштування"
2. Натисніть "🕐 Розклад"
3. Виберіть готовий варіант або введіть свій cron-вираз
   Приклади:
   • "0 9 * * 1"   — щопонеділка о 9:00
   • "0 */12 * * *" — кожні 12 годин
   • "0 8 * * 1-5"  — по буднях о 8:00
```

### Сценарій 4 — Експорт звіту в CSV

```
Відкрийте звіт аудиту → кнопка "📤 Експорт CSV"
→ Бот надішле файл з усіма відкритими проблемами
→ Відкрийте в Excel або Google Sheets для опрацювання
```

### Сценарій 5 — Управління через адмін-панель

```
1. Відкрийте у браузері: http://localhost:8000/admin
   (або https://yourdomain.com/admin у продакшн)
2. Введіть ADMIN_USERNAME та ADMIN_PASSWORD з .env
3. Доступні розділи:
   • Dashboard — загальна статистика
   • Users — список користувачів, бан, зміна тарифу
   • Stores — всі магазини всіх користувачів
   • Audits — журнал аудитів
   • Subscriptions — активні підписки та платежі
```

---

## Типові помилки та їх вирішення

### При запуску

---

**Помилка:** `Error: No such service: migrate` або `service "migrate" doesn't exist`

**Причина:** Сервіс `migrate` має профіль `tools` і не запускається автоматично.

**Рішення:**
```bash
# Правильна команда
docker-compose run --rm migrate
# або
make migrate
```

---

**Помилка:** `pydantic_core.ValidationError: bot_token / Field required`

**Причина:** Файл `.env` відсутній або `BOT_TOKEN` не заповнений.

**Рішення:**
```bash
cp .env.example .env
# Відкрийте .env і вкажіть BOT_TOKEN=ваш_токен
```

---

**Помилка:** `connection refused` для PostgreSQL або Redis

**Причина:** Контейнери ще не запустились або Docker Desktop не працює.

**Рішення:**
```bash
# Перевірте стан контейнерів
docker-compose ps

# Перезапустіть
docker-compose down && docker-compose up -d

# Перевірте, чи Docker Desktop запущений
```

---

**Помилка:** `role "shopauditbot" does not exist`

**Причина:** Міграції запущено до того, як PostgreSQL-контейнер повністю ініціалізувався.

**Рішення:**
```bash
# Зачекайте 10-15 секунд після docker-compose up, потім:
make migrate
```

---

### Під час роботи бота

---

**Помилка:** Бот не відповідає

**Діагностика:**
```bash
docker-compose logs bot --tail=50
```

**Можливі причини:**
- Неправильний `BOT_TOKEN` → перевірте у @BotFather
- Проблема з мережею → перевірте доступ до `api.telegram.org`
- Контейнер упав → `docker-compose restart bot`

---

**Помилка:** `Sitemap не знайдено` під час аудиту

**Причина:** Сайт не має стандартного sitemap або захищений від ботів.

**Рішення:**
- Вкажіть повний URL sitemap вручну при додаванні магазину
- Перевірте, чи sitemap доступний: відкрийте `https://вашсайт.com/sitemap.xml` у браузері
- Перевірте `robots.txt` — можливо, там є `Disallow: /sitemap.xml`

---

**Помилка:** `❌ Не удалось создать платёж` при оплаті

**Причина:** Ключі платіжного провайдера не налаштовані або неправильні.

**Рішення для тестування Stripe:**
```env
STRIPE_SECRET_KEY=sk_test_...    # ключ з Stripe Dashboard (тестовий режим)
STRIPE_WEBHOOK_SECRET=whsec_...  # з Stripe Dashboard → Webhooks
```
```bash
# Для тестових webhook Stripe потрібен stripe-cli:
stripe listen --forward-to localhost:8000/api/webhooks/stripe
```

---

**Помилка:** Celery worker не запускає аудити

**Діагностика:**
```bash
docker-compose logs celery_worker --tail=50
docker-compose logs celery_beat --tail=50
```

**Рішення:**
```bash
# Перезапустити worker
docker-compose restart celery_worker celery_beat

# Перевірити Redis
docker-compose exec redis redis-cli ping
# → PONG (якщо Redis працює)
```

---

### При деплої

---

**Помилка:** `SSL: CERTIFICATE_VERIFY_FAILED` або сайт відкривається за HTTP

**Причина:** SSL-сертифікат не отримано або Nginx не перезапущено після його отримання.

**Рішення:**
```bash
# Переконайтесь, що домен вказує на IP сервера
# Потім отримайте сертифікат:
docker-compose -f docker-compose.prod.yml run --rm certbot \
  certonly --webroot -w /var/www/certbot \
  -d yourdomain.com --email your@email.com --agree-tos

# Перезапустіть nginx
docker-compose -f docker-compose.prod.yml restart nginx
```

---

**Помилка:** Webhook не реєструється (`{"ok":false,"description":"Bad Request"}`)

**Причина:** URL webhook недоступний ззовні або неправильно вказаний.

**Рішення:**
```bash
# Перевірте, що сервер відповідає
curl https://yourdomain.com/api/health

# Зареєструйте webhook знову
curl "https://api.telegram.org/bot<TOKEN>/setWebhook" \
  -d "url=https://yourdomain.com/api/telegram/webhook" \
  -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>"

# Перевірте статус webhook
curl "https://api.telegram.org/bot<TOKEN>/getWebhookInfo"
```

---

## Плани розвитку

### v1.1 — Покращення UX
- [ ] Локалізація на English та Ukrainian (i18n middleware вже є, потрібні переклади)
- [ ] Онбординг-wizard для нових користувачів
- [ ] Сповіщення про завершення аудиту з inline-кнопкою "Відкрити звіт"
- [ ] Налаштування порогів для кожної перевірки через бота

### v1.2 — Нові перевірки
- [ ] **Перевірка доступності URL товару** — виявляти 404-сторінки в каталозі
- [ ] **Перевірка канонічних URL** — дублі через різні параметри
- [ ] **Перевірка robots.txt** — закриті від індексації важливі сторінки
- [ ] **Перевірка розміру зображень** — дуже великі файли (> 2 МБ)
- [ ] **Перевірка структурованих даних** — валідація за Schema.org специфікацією

### v1.3 — Командна робота (Agency)
- [ ] Запрошення членів команди за посиланням
- [ ] Розподіл прав: viewer / editor / admin
- [ ] Спільні магазини для кількох акаунтів

### v1.4 — Аналітика
- [ ] Графіки динаміки помилок у часі
- [ ] Порівняння кількох аудитів на одному графіку
- [ ] Топ-10 найпроблемніших товарів
- [ ] Щотижневий email-дайджест (SendGrid/Mailgun)

### v2.0 — Платформа
- [ ] Підтримка WordPress/WooCommerce API (не тільки sitemap)
- [ ] Інтеграція з Google Search Console (дані про кліки та позиції)
- [ ] Webhook-нотифікації у Slack/Discord
- [ ] REST API для зовнішніх інтеграцій (з API-ключами)
- [ ] White-label режим для агенцій

---

## Розробка та внесок

```bash
# Форкніть репозиторій і клонуйте
git clone https://github.com/your-username/telegram_audit_Bot.git

# Створіть гілку для фічі
git checkout -b feature/my-new-check

# Запустіть тести перед комітом
make test

# Перевірте код
make lint

# Надішліть Pull Request
```

**Стиль коду:** `ruff` (line-length=100, Python 3.11+)  
**Типізація:** mypy строгий режим для нових модулів  
**Тести:** pytest-asyncio, мінімальне покриття нових функцій — 80%

---

## Ліцензія

MIT License — дивіться файл `LICENSE`.

---

*Питання та пропозиції — у Issues репозиторію.*
