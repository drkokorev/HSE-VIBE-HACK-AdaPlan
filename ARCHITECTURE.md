# Архитектура Telegram Calendar Bot

## Общее описание

Telegram Calendar Bot — это интеллектуальный бот-календарь, который помогает пользователям управлять событиями через естественный язык. Бот использует LLM для понимания команд, анализирует привычки пользователей и предоставляет умные рекомендации.

## Технологический стек

### Backend
- **Python 3.11+** — основной язык программирования
- **aiogram 3.4.1** — фреймворк для работы с Telegram Bot API
- **SQLAlchemy 2.0.23** — ORM для работы с базой данных
- **psycopg2-binary 2.9.9** — драйвер PostgreSQL
- **pydantic 2.5.2** — валидация данных и схемы
- **httpx 0.25.2** — асинхронный HTTP-клиент
- **pytz 2023.3** — работа с часовыми поясами
- **python-dateutil 2.8.2** — парсинг дат

### AI/ML
- **OpenRouter API** — LLM для понимания естественного языка и генерации ответов
- **OpenAI Whisper API** — транскрибация голосовых сообщений

### База данных
- **PostgreSQL 15** — реляционная база данных
- **Docker** — контейнеризация PostgreSQL

### Инфраструктура
- **Docker** — контейнеризация приложения
- **Docker Compose** — оркестрация контейнеров

## Архитектура системы

```
┌─────────────────────────────────────────────────────────────┐
│                    Telegram Users                            │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│              Telegram Bot API (aiogram)                     │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  telegram_bot.py                                     │  │
│  │  - Обработка команд (/start, /help, /habits, /weekly)│  │
│  │  - Обработка текстовых сообщений                      │  │
│  │  - Обработка голосовых сообщений                      │  │
│  └──────────────────────────────────────────────────────┘  │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│              NLP Agent (nlp_agent.py)                       │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  - Разбор интентов через LLM                         │  │
│  │  - Создание/редактирование/удаление событий         │  │
│  │  - Обработка повторяющихся событий                   │  │
│  │  - Интеграция умных советов                         │  │
│  └──────────────────────────────────────────────────────┘  │
└───────┬───────────────────────────────────────┬─────────────┘
        │                                       │
        ▼                                       ▼
┌───────────────────┐              ┌──────────────────────────┐
│  LLM Client       │              │  STT Client              │
│  (llm_client.py)  │              │  (stt_client.py)         │
│  - OpenRouter API │              │  - OpenAI Whisper        │
└───────────────────┘              └──────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│              Database Layer (SQLAlchemy)                     │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  models.py                                           │  │
│  │  - User                                              │  │
│  │  - Event                                             │  │
│  │  - HabitStats                                        │  │
│  └──────────────────────────────────────────────────────┘  │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│              PostgreSQL Database                            │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│              Background Workers (scheduler.py)              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  - reminder_worker() - проверка напоминаний (60 сек)│  │
│  │  - analyze_habits_worker() - анализ привычек (1 раз │  │
│  │    в сутки)                                         │  │
│  │  - weekly_report_worker() - отчёты (воскресенье 18:00)│ │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│              Analytics Modules                               │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  habit_detector.py - анализ повторяющихся паттернов  │  │
│  │  smart_tips.py - генерация умных советов             │  │
│  │  weekly_report.py - еженедельные отчёты              │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## Структура проекта

```
vibe_calend/
├── bot/
│   ├── app/
│   │   ├── __init__.py              # Инициализация пакета
│   │   ├── config.py                # Конфигурация (env-переменные)
│   │   ├── database.py              # Подключение к БД, миграции
│   │   ├── models.py                # SQLAlchemy модели
│   │   ├── schemas.py               # Pydantic схемы для валидации
│   │   ├── llm_client.py           # Клиент OpenRouter API
│   │   ├── stt_client.py           # Клиент OpenAI Whisper
│   │   ├── nlp_agent.py            # Обработка запросов пользователя
│   │   ├── telegram_bot.py         # Хэндлеры Telegram-бота
│   │   ├── scheduler.py            # Планировщик фоновых задач
│   │   ├── habit_detector.py       # Детектор привычек
│   │   ├── smart_tips.py          # Умные советы
│   │   ├── weekly_report.py        # Еженедельные отчёты
│   │   └── main.py                 # Точка входа приложения
│   ├── Dockerfile                  # Образ Docker для бота
│   ├── requirements.txt            # Python зависимости
│   └── .env                        # Переменные окружения
├── docker-compose.yml              # Конфигурация Docker Compose
├── README.md                       # Документация проекта
├── ARCHITECTURE.md                 # Этот файл
└── .gitignore                      # Исключения для Git
```

## Модули и их назначение

### 1. config.py
**Назначение:** Управление конфигурацией приложения

**Функции:**
- Загрузка переменных окружения из `.env`
- Предоставление настроек через класс `Settings`
- Валидация DATABASE_URL

**Переменные:**
- `TELEGRAM_BOT_TOKEN` — токен Telegram-бота
- `DATABASE_URL` — строка подключения к PostgreSQL
- `OPENROUTER_API_KEY` — ключ API OpenRouter
- `OPENROUTER_MODEL` — модель LLM (по умолчанию "openrouter/auto")
- `OPENAI_API_KEY` — ключ API OpenAI для Whisper
- `DEFAULT_TIMEZONE` — часовой пояс по умолчанию
- `REMINDER_CHECK_INTERVAL_SECONDS` — интервал проверки напоминаний

### 2. database.py
**Назначение:** Работа с базой данных

**Функции:**
- Создание SQLAlchemy engine и сессий
- Инициализация БД (`init_db()`)
- Автоматические миграции (добавление новых колонок)
- Генератор сессий БД (`get_db()`)

### 3. models.py
**Назначение:** SQLAlchemy модели для базы данных

**Модели:**

#### User
- `id` — первичный ключ
- `telegram_id` — ID пользователя в Telegram (уникальный)
- `timezone` — часовой пояс пользователя
- `created_at` — дата создания

#### Event
- `id` — первичный ключ
- `user_id` — внешний ключ на User
- `title` — название события
- `description` — описание
- `start_utc` — время начала (UTC)
- `end_utc` — время окончания (UTC)
- `remind_at_utc` — время напоминания (UTC)
- `reminder_sent` — флаг отправки напоминания
- `moved_count` — количество переносов события
- `cancelled` — флаг отмены события
- `created_at`, `updated_at` — временные метки

#### HabitStats
- `id` — первичный ключ
- `user_id` — внешний ключ на User
- `habit_name` — нормализованное название привычки
- `habit_title` — отображаемое название
- `frequency` — частота (daily/weekly/custom)
- `average_start_time` — среднее время начала
- `average_duration_minutes` — средняя длительность
- `count_occurrences` — количество вхождений
- `last_occurrence_at` — последнее вхождение
- `typical_days` — типичные дни недели
- `confidence_score` — уверенность в привычке (0-100)

### 4. schemas.py
**Назначение:** Pydantic схемы для валидации данных

**Схемы:**
- `EventCreate`, `EventUpdate`, `EventOut` — схемы событий
- `CreateEventIntent`, `UpdateEventIntent`, `MoveEventIntent`, `DeleteEventIntent`, `ListEventsIntent`, `HelpIntent` — интенты пользователя

### 5. llm_client.py
**Назначение:** Интеграция с OpenRouter API

**Функции:**
- `call_intent_llm()` — вызов LLM для разбора запроса пользователя
- Формирование системного промпта с инструкциями
- Парсинг JSON-ответа от LLM
- Обработка ошибок API

**Промпт включает:**
- Описание доступных интентов
- Форматы JSON для каждого интента
- Правила интерпретации дат и времени
- Поддержку повторяющихся событий

### 6. stt_client.py
**Назначение:** Транскрибация голосовых сообщений

**Функции:**
- `transcribe_voice()` — отправка аудио в OpenAI Whisper API
- Обработка временных файлов
- Обработка ошибок транскрибации

### 7. nlp_agent.py
**Назначение:** Основная логика обработки запросов пользователя

**Функции:**
- `handle_user_query()` — главная функция обработки запросов
- `handle_create_event()` — создание событий (включая повторяющиеся)
- `handle_list_events()` — получение списка событий
- `handle_delete_event()` — удаление событий
- `handle_update_event()` — обновление событий
- `handle_move_event()` — перенос событий
- `_create_single_event()` — создание одного события
- `_create_recurring_events()` — создание повторяющихся событий
- `get_or_create_user()` — получение/создание пользователя
- `get_user_timezone()` — получение часового пояса пользователя

**Особенности:**
- Поддержка повторяющихся событий (каждую среду и пятницу)
- Автоматическая генерация умных советов
- Обработка относительных дат ("завтра", "в понедельник")

### 8. telegram_bot.py
**Назначение:** Обработчики Telegram-бота

**Хэндлеры:**
- `start_command()` — команда /start
- `help_command()` — команда /help
- `habits_command()` — команда /habits
- `weekly_command()` — команда /weekly
- `text_handler()` — обработка текстовых сообщений
- `voice_handler()` — обработка голосовых сообщений
- `download_file()` — скачивание файлов из Telegram
- `setup_bot()` — настройка бота и диспетчера

**Особенности:**
- Интеграция с умными советами (отправка отдельным сообщением)
- Обработка ошибок с дружелюбными сообщениями

### 9. scheduler.py
**Назначение:** Фоновые задачи

**Workers:**

#### reminder_worker()
- Проверяет события с напоминаниями каждые 60 секунд
- Отправляет напоминания пользователям
- Помечает напоминания как отправленные

#### analyze_habits_worker()
- Анализирует привычки пользователей раз в сутки
- Вызывает `analyze_user_habits()` для каждого пользователя
- Сохраняет результаты в `HabitStats`

#### weekly_report_worker()
- Генерирует еженедельные отчёты каждое воскресенье в 18:00
- Отправляет отчёты всем пользователям
- Использует `generate_weekly_report()`

### 10. habit_detector.py
**Назначение:** Анализ привычек пользователя

**Функции:**
- `detect_habits()` — основной алгоритм детекции привычек
- `analyze_user_habits()` — публичный API для анализа
- `save_habits_to_db()` — сохранение результатов в БД
- `format_habits_report()` — форматирование отчёта для пользователя
- `_detect_frequency()` — определение частоты (daily/weekly/custom)
- `_get_typical_days()` — определение типичных дней недели
- `_average_time()` — вычисление среднего времени
- `_calculate_confidence()` — вычисление уверенности в привычке

**Алгоритм:**
1. Группировка событий по нормализованному названию
2. Анализ частоты повторения
3. Определение типичных дней недели
4. Вычисление среднего времени и длительности
5. Расчёт уверенности в привычке
6. Сохранение в БД при уверенности >= 30%

### 11. smart_tips.py
**Назначение:** Генерация умных советов

**Функции:**
- `generate_smart_suggestions()` — главная функция генерации советов
- `_check_day_overload()` — проверка перегрузки дня
- `_check_work_life_balance()` — проверка баланса работы/отдыха
- `_check_frequent_postpones()` — проверка частых переносов
- `_suggest_habit_confirmation()` — предложение подтверждения привычек

**Типы советов:**
- Перегруз дня (слишком много событий на один день)
- Отсутствие баланса (только рабочие события)
- Частые переносы (событие переносилось 3+ раза)
- Подтверждение привычек (предложение автоматического резервирования времени)

### 12. weekly_report.py
**Назначение:** Генерация еженедельных отчётов

**Функции:**
- `generate_weekly_report()` — генерация отчёта для пользователя
- `_calculate_statistics()` — вычисление статистики
- `_format_report()` — форматирование отчёта
- `_generate_recommendation()` — генерация рекомендаций

**Содержание отчёта:**
- Общее количество событий
- Разбивка по категориям (рабочие/личные/спорт/прочие)
- Количество перенесённых и отменённых событий
- Общее время занятости
- Выявленные привычки
- Рекомендации

### 13. main.py
**Назначение:** Точка входа приложения

**Функции:**
- `main()` — главная функция
- Инициализация БД
- Настройка бота
- Запуск всех планировщиков параллельно через `asyncio.gather()`

## Потоки данных

### Создание события

```
Пользователь → Telegram Bot API
    ↓
telegram_bot.py (text_handler)
    ↓
nlp_agent.py (handle_user_query)
    ↓
llm_client.py (call_intent_llm) → OpenRouter API
    ↓
nlp_agent.py (handle_create_event)
    ↓
database.py → PostgreSQL (INSERT INTO events)
    ↓
smart_tips.py (generate_smart_suggestions) → дополнительный совет
    ↓
Пользователь (ответ)
```

### Анализ привычек

```
scheduler.py (analyze_habits_worker) - раз в сутки
    ↓
habit_detector.py (analyze_user_habits)
    ↓
habit_detector.py (detect_habits) - анализ событий
    ↓
habit_detector.py (save_habits_to_db)
    ↓
PostgreSQL (INSERT/UPDATE habit_stats)
```

### Напоминания

```
scheduler.py (reminder_worker) - каждые 60 секунд
    ↓
PostgreSQL (SELECT events WHERE remind_at_utc <= NOW())
    ↓
telegram_bot.py (send_reminder)
    ↓
Telegram Bot API → Пользователь
```

## База данных

### Схема базы данных

```sql
-- Таблица пользователей
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    timezone VARCHAR,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Таблица событий
CREATE TABLE events (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    title VARCHAR NOT NULL,
    description TEXT,
    start_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    end_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    remind_at_utc TIMESTAMP WITH TIME ZONE,
    reminder_sent BOOLEAN DEFAULT FALSE,
    moved_count INTEGER DEFAULT 0,
    cancelled BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Таблица статистики привычек
CREATE TABLE habit_stats (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    habit_name VARCHAR NOT NULL,
    habit_title VARCHAR NOT NULL,
    frequency VARCHAR,
    average_start_time VARCHAR,
    average_duration_minutes INTEGER,
    count_occurrences INTEGER DEFAULT 0,
    last_occurrence_at TIMESTAMP WITH TIME ZONE,
    typical_days VARCHAR,
    confidence_score INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Индексы
CREATE INDEX idx_users_telegram_id ON users(telegram_id);
CREATE INDEX idx_events_user_id ON events(user_id);
CREATE INDEX idx_events_start_utc ON events(start_utc);
CREATE INDEX idx_events_remind_at_utc ON events(remind_at_utc);
CREATE INDEX idx_habit_stats_user_id ON habit_stats(user_id);
```

### Миграции

Миграции выполняются автоматически при старте приложения через `init_db()`:
- Проверка существования таблиц
- Добавление новых колонок при необходимости
- Создание индексов

## Интеграции

### OpenRouter API
- **Назначение:** Понимание естественного языка
- **Эндпоинт:** `https://openrouter.ai/api/v1/chat/completions`
- **Модель:** `openrouter/auto` (или другая из настроек)
- **Использование:** Разбор команд пользователя, генерация JSON-интентов

### OpenAI Whisper API
- **Назначение:** Транскрибация голосовых сообщений
- **Модель:** `whisper-1`
- **Язык:** Русский (ru)
- **Использование:** Преобразование голосовых сообщений в текст

### Telegram Bot API
- **Назначение:** Взаимодействие с пользователями
- **Методы:** Long polling (не требует вебхуков)
- **Использование:** Получение сообщений, отправка ответов, скачивание файлов

## Асинхронность

Приложение использует асинхронную архитектуру:
- **aiogram** — асинхронный фреймворк
- **httpx** — асинхронный HTTP-клиент
- **asyncio.gather()** — параллельный запуск задач
- Все обработчики — async функции

## Обработка ошибок

- Try-except блоки во всех критических местах
- Логирование ошибок в консоль
- Дружелюбные сообщения пользователю при ошибках
- Graceful degradation (бот продолжает работать при ошибках в отдельных модулях)

## Безопасность

- Переменные окружения для секретов (токены, ключи API)
- `.env` файл в `.gitignore`
- Валидация входных данных через Pydantic
- SQL-инъекции предотвращены через SQLAlchemy ORM

## Масштабируемость

- Stateless архитектура (все данные в БД)
- Возможность горизонтального масштабирования (несколько инстансов бота)
- Эффективные запросы к БД с индексами
- Кэширование не требуется (простая архитектура)

## Мониторинг и логирование

- Логирование в консоль (stdout)
- Префиксы для разных модулей: `[DATABASE]`, `[MAIN]`, `[HABITS]`, `[WEEKLY]`
- Ошибки логируются с traceback
- Docker логи доступны через `docker compose logs`

## Развёртывание

1. **Docker Compose** — основной способ развёртывания
2. **Контейнеры:**
   - `calendar_db` — PostgreSQL
   - `telegram_calendar_bot` — приложение бота
3. **Volumes:** PostgreSQL данные сохраняются в Docker volume
4. **Health checks:** PostgreSQL проверяется перед запуском бота

## Будущие улучшения

- Миграции через Alembic (вместо автоматических)
- Кэширование результатов анализа привычек
- Webhook вместо long polling для масштабирования
- Метрики и мониторинг (Prometheus, Grafana)
- Unit и интеграционные тесты
- API для внешних интеграций

