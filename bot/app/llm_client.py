"""Клиент для работы с OpenRouter API."""
import json
import httpx
from typing import Dict, Any, Optional
from datetime import datetime
from .config import settings


async def call_intent_llm(user_text: str, now_local: datetime, user_timezone: str) -> Dict[str, Any]:
    """
    Вызывает LLM через OpenRouter для разбора запроса пользователя.
    
    Возвращает JSON-объект с интентом и параметрами.
    """
    system_prompt = """Ты — ассистент для управления личным календарём в Telegram-боте.
Пользователь пишет по-русски.

Твоя задача — разобрать его фразу и вернуть строго JSON без дополнительного текста.

Доступные интенты:
- "create_event" — создать событие
- "update_event" — изменить событие
- "move_event" — перенести событие на другую дату/время
- "delete_event" — удалить событие
- "list_events" — показать события
- "advice" — дать совет по планированию (на фразы "помоги", "дай совет", "я ничего не успеваю", "как спланировать день/неделю")
- "help" — показать справку

Текущая дата и время: {now_local_str} (часовой пояс: {timezone})

Для create_event верни JSON:
{{
  "intent": "create_event",
  "title": "название события",
  "description": "описание (опционально)",
  "date": "YYYY-MM-DD",
  "start_time": "HH:MM",
  "end_time": "HH:MM (опционально, если указана длительность)",
  "duration_minutes": число минут (опционально, если указано время окончания),
  "remind_offset_minutes": число минут до начала для напоминания (опционально),
  "repeat_days": ["monday", "wednesday", "friday"] (опционально, массив дней недели для повторения),
  "repeat_until": "YYYY-MM-DD" (опционально, до какой даты повторять, если не указано - до конца месяца)
}}

ВАЖНО: Используй repeat_days ТОЛЬКО если пользователь ЯВНО указал повторение:
- "каждую среду", "каждый понедельник", "каждую среду и пятницу"
- "по средам", "по понедельникам"
- "на протяжении месяца", "в этом месяце", "на протяжении недели"
- "еженедельно", "ежедневно"

НЕ используй repeat_days для обычных запросов типа:
- "создай встречу в среду" (это одно событие на среду)
- "встреча в понедельник и пятницу" (это два отдельных события)
- "тренировка завтра" (это одно событие)

Если указан период повторения (например, "в этом месяце", "на протяжении месяца"), используй repeat_until.

Для delete_event:
{{
  "intent": "delete_event",
  "title": "название или часть названия",
  "date": "YYYY-MM-DD (опционально)"
}}

Для list_events:
{{
  "intent": "list_events",
  "period": "day" или "week",
  "date": "YYYY-MM-DD (опционально, по умолчанию сегодня)"
}}

Для move_event:
{{
  "intent": "move_event",
  "title": "название события",
  "date": "текущая дата события (опционально)",
  "new_date": "YYYY-MM-DD",
  "new_start_time": "HH:MM",
  "new_end_time": "HH:MM (опционально)",
  "new_duration_minutes": число минут (опционально)
}}

Для update_event:
{{
  "intent": "update_event",
  "title": "название существующего события",
  "date": "дата события (опционально)",
  "new_title": "новое название (опционально)",
  "new_description": "новое описание (опционально)",
  "new_date": "новая дата (опционально)",
  "new_start_time": "новое время начала (опционально)",
  "new_end_time": "новое время окончания (опционально)",
  "new_duration_minutes": новая длительность в минутах (опционально),
  "remind_offset_minutes": новое напоминание в минутах до начала (опционально)
}}

Для help:
{{
  "intent": "help"
}}

Важно:
- Интерпретируй относительные даты: "сегодня", "завтра", "послезавтра", "в понедельник", "через 2 дня" относительно {now_local_str}
- Для времени: "утром" = 09:00, "днём" = 14:00, "вечером" = 19:00, "ночью" = 22:00
- Для напоминаний: "за час" = 60, "за 10 минут" = 10, "за день" = 1440
- Для повторяющихся событий: "каждую среду" = {{"repeat_days": ["wednesday"]}}, "каждую среду и пятницу" = {{"repeat_days": ["wednesday", "friday"]}}
- Дни недели: monday, tuesday, wednesday, thursday, friday, saturday, sunday
- "в этом месяце" означает repeat_until = последний день текущего месяца
- Если не можешь определить интент, верни {{"intent": "help"}}

Для advice верни JSON:
{{
  "intent": "advice",
  "scope": "day | week | generic | overload",
  "focus_date": "YYYY-MM-DD или null"
}}

scope:
- "day" — если запрос про "сегодня/завтра/конкретный день"
- "week" — если про "неделю"
- "overload" — если пользователь жалуется на перегруз ("я ничего не успеваю", "слишком много дел")
- "generic" — если общий вопрос типа "как лучше планировать время?"

Если пользователь просит помощи, совета, жалуется на перегруз, используй intent "advice".

- Верни ТОЛЬКО JSON, без markdown, без объяснений."""

    now_local_str = now_local.strftime("%Y-%m-%d %H:%M:%S")
    
    prompt = system_prompt.format(now_local_str=now_local_str, timezone=user_timezone)
    
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/telegram-calendar-bot",
        "X-Title": "Telegram Calendar Bot"
    }
    
    payload = {
        "model": settings.openrouter_model,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_text}
        ],
        "temperature": 0.3,
    }
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=payload
            )
            response.raise_for_status()
            result = response.json()
            
            # Извлекаем JSON из ответа
            content = result["choices"][0]["message"]["content"].strip()
            
            # Убираем markdown код блоки, если есть
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()
            
            # Парсим JSON
            intent_data = json.loads(content)
            return intent_data
            
    except (httpx.HTTPError, json.JSONDecodeError, KeyError) as e:
        # В случае ошибки возвращаем help интент
        return {"intent": "help"}


async def call_llm_for_advice(system_prompt: str, user_content: str) -> str:
    """
    Вызывает LLM для генерации совета по планированию.
    
    Args:
        system_prompt: Системный промпт
        user_content: Контекст для пользователя
        
    Returns:
        Текст совета
    """
    try:
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "HTTP-Referer": "https://github.com/your-repo",
            "X-Title": "Telegram Calendar Bot",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": settings.openrouter_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            "temperature": 0.7,
            "max_tokens": 500
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
            
            advice = result["choices"][0]["message"]["content"].strip()
            return advice
            
    except Exception as e:
        print(f"[ADVICE] Ошибка при генерации совета: {e}")
        # Fallback совет
        return """🧠 *Совет по планированию*

К сожалению, не удалось сгенерировать персональный совет. Вот общие рекомендации:

1. **Приоритет важного**: Сначала делай задачи Q1 (важно и срочно), затем Q2 (важно, но не срочно)

2. **Минимизируй Q3/Q4**: Старайся делегировать или отказываться от неважных задач

3. **Планируй заранее**: Выделяй время для важных долгосрочных задач (Q2)

4. **Баланс**: Не забывай про отдых и личное время

Используй команду /matrix, чтобы увидеть распределение задач по приоритетам."""


async def classify_event_priority(
    title: str,
    description: Optional[str],
    start_local: datetime,
    end_local: datetime,
) -> tuple[bool, bool, int]:
    """
    Классифицирует событие по матрице Эйзенхауэра через LLM.
    
    Returns:
        (is_important, is_urgent, eisenhower_quadrant)
        quadrant: 1 (Q1), 2 (Q2), 3 (Q3), 4 (Q4)
    """
    system_prompt = """Ты — помощник для классификации задач по матрице Эйзенхауэра.

Матрица Эйзенхауэра делит задачи на 4 квадранта:

Q1 (Важно и срочно) — делать сразу:
- Дедлайны работы
- Критические проблемы
- Срочные важные встречи
- Здоровье (врач, лечение)

Q2 (Важно, но не срочно) — планировать:
- Долгосрочные проекты
- Развитие навыков
- Профилактика здоровья
- Стратегическое планирование
- Чтение, обучение

Q3 (Не важно, но срочно) — делегировать/минимизировать:
- Ненужные встречи "для галочки"
- Срочные, но неважные письма
- Прерывания от других
- Рутинные задачи с дедлайном

Q4 (Не важно и не срочно) — по возможности убрать:
- Бездумный скролл соцсетей
- Бесцельное времяпрепровождение
- Нерелевантные активности

Верни строго JSON:
{
  "is_important": true/false,
  "is_urgent": true/false,
  "quadrant": 1/2/3/4
}

Важно:
- Здоровье, дедлайны, важные проекты → обычно Q1 или Q2
- Встречи "для галочки", срочные но неважные дела → Q3
- Бездумные активности → Q4
- Если не уверен, выбирай Q2 (важно, но не срочно)

Верни ТОЛЬКО JSON, без markdown, без объяснений."""

    # Формируем контекст для LLM
    context = f"Название: {title}\n"
    if description:
        context += f"Описание: {description}\n"
    context += f"Время: {start_local.strftime('%d.%m.%Y %H:%M')} - {end_local.strftime('%H:%M')}\n"
    
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/telegram-calendar-bot",
        "X-Title": "Telegram Calendar Bot"
    }
    
    payload = {
        "model": settings.openrouter_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Классифицируй это событие:\n{context}"}
        ],
        "temperature": 0.3,
    }
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=payload
            )
            response.raise_for_status()
            result = response.json()
            
            # Извлекаем JSON из ответа
            content = result["choices"][0]["message"]["content"].strip()
            
            # Убираем markdown код блоки, если есть
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()
            
            # Парсим JSON
            classification = json.loads(content)
            
            is_important = classification.get("is_important", False)
            is_urgent = classification.get("is_urgent", False)
            quadrant = classification.get("quadrant", 2)  # По умолчанию Q2
            
            # Проверяем корректность квадранта
            if quadrant not in [1, 2, 3, 4]:
                quadrant = 2
            
            # Синхронизируем is_important и is_urgent с квадрантом
            if quadrant == 1:
                is_important = True
                is_urgent = True
            elif quadrant == 2:
                is_important = True
                is_urgent = False
            elif quadrant == 3:
                is_important = False
                is_urgent = True
            elif quadrant == 4:
                is_important = False
                is_urgent = False
            
            return is_important, is_urgent, quadrant
            
    except (httpx.HTTPError, json.JSONDecodeError, KeyError) as e:
        print(f"[EISENHOWER] Ошибка классификации: {e}")
        # Безопасный fallback: Q2 (важно, но не срочно)
        return True, False, 2

