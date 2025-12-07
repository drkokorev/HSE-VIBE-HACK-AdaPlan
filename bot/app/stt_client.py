"""Клиент для транскрибации голосовых сообщений через OpenAI Whisper API."""
import tempfile
import os
from openai import OpenAI
from .config import settings


async def transcribe_voice(file_bytes: bytes) -> str:
    """
    Транскрибирует голосовое сообщение в текст через OpenAI Whisper API.
    
    Args:
        file_bytes: Байты аудиофайла (OGG из Telegram)
        
    Returns:
        Текст транскрибации
        
    Raises:
        Exception: При ошибке транскрибации
    """
    try:
        if not settings.openai_api_key:
            raise Exception("OPENAI_API_KEY не настроен. Установите переменную окружения OPENAI_API_KEY.")
        
        client = OpenAI(api_key=settings.openai_api_key)
        
        # Сохраняем во временный файл для API
        tmp_file_path = None
        
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".ogg") as tmp_file:
                tmp_file.write(file_bytes)
                tmp_file_path = tmp_file.name
            
            print(f"[WHISPER] Отправляю файл в OpenAI Whisper API: {len(file_bytes)} байт")
            
            with open(tmp_file_path, "rb") as audio_file:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language="ru"
                )
                text = transcript.text.strip()
                print(f"[WHISPER] Транскрибация завершена: {text[:50]}...")
                return text
                
        finally:
            # Удаляем временный файл
            if tmp_file_path and os.path.exists(tmp_file_path):
                try:
                    os.unlink(tmp_file_path)
                except Exception as e:
                    print(f"[WHISPER] Не удалось удалить временный файл: {e}")
                
    except Exception as e:
        error_str = str(e)
        print(f"[WHISPER] Ошибка транскрибации: {e}")
        
        # Обработка специфичных ошибок OpenAI
        if "insufficient_quota" in error_str or "429" in error_str:
            raise Exception(
                "Квота OpenAI API исчерпана. Проверьте баланс и настройки биллинга на https://platform.openai.com/account/billing"
            )
        elif "401" in error_str or "invalid_api_key" in error_str.lower():
            raise Exception(
                "Неверный API ключ OpenAI. Проверьте переменную окружения OPENAI_API_KEY"
            )
        elif "rate_limit" in error_str.lower():
            raise Exception(
                "Превышен лимит запросов. Подождите немного и попробуйте снова."
            )
        else:
            import traceback
            traceback.print_exc()
            raise Exception(f"Ошибка транскрибации: {error_str}")

