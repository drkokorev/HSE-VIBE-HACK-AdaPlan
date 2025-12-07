# Команды для отправки проекта на Git

## Первоначальная настройка Git (если ещё не настроен)

```bash
# Установите имя пользователя (если ещё не установлено)
git config --global user.name "Ваше Имя"

# Установите email (если ещё не установлен)
git config --global user.email "your.email@example.com"
```

## Создание репозитория на GitHub

1. Перейдите на [GitHub](https://github.com) и войдите в аккаунт
2. Нажмите кнопку **"New repository"** (или перейдите по ссылке https://github.com/new)
3. Заполните:
   - **Repository name**: `vibe_calend` (или другое имя)
   - **Description**: "Telegram Calendar Bot with LLM, Voice Input, and Eisenhower Matrix"
   - Выберите **Public** или **Private**
   - **НЕ** ставьте галочки на "Add a README file", "Add .gitignore", "Choose a license" (у нас уже есть)
4. Нажмите **"Create repository"**

## Команды для отправки проекта

### 1. Инициализация Git (если ещё не инициализирован)

```bash
# Перейдите в корневую директорию проекта
cd C:\Users\Степан\Desktop\vibe_calend

# Инициализируйте Git репозиторий
git init
```

### 2. Добавление всех файлов

```bash
# Добавьте все файлы в staging area
git add .

# Проверьте, что добавлено (опционально)
git status
```

### 3. Создание первого коммита

```bash
# Создайте первый коммит
git commit -m "Initial commit: Telegram Calendar Bot with LLM, Voice Input, and Eisenhower Matrix"
```

### 4. Подключение к удалённому репозиторию

```bash
# Замените YOUR_USERNAME и YOUR_REPO_NAME на ваши данные
# Например: git remote add origin https://github.com/username/vibe_calend.git
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git

# Проверьте подключение (опционально)
git remote -v
```

### 5. Отправка на GitHub

```bash
# Отправьте код на GitHub (ветка main)
git branch -M main
git push -u origin main
```

## Если репозиторий уже существует

Если вы уже создали репозиторий и хотите обновить его:

```bash
# Добавьте изменения
git add .

# Создайте коммит
git commit -m "Update: описание изменений"

# Отправьте на GitHub
git push
```

## Полезные команды Git

### Просмотр статуса
```bash
git status
```

### Просмотр истории коммитов
```bash
git log --oneline
```

### Просмотр изменений
```bash
git diff
```

### Отмена изменений (до коммита)
```bash
# Отменить изменения в конкретном файле
git restore <filename>

# Отменить все изменения
git restore .
```

### Создание новой ветки
```bash
git checkout -b feature/new-feature
```

### Переключение между ветками
```bash
git checkout main
```

### Слияние веток
```bash
git merge feature/new-feature
```

## Важные замечания

⚠️ **ВНИМАНИЕ**: Файл `bot/.env` с секретными ключами **НЕ** будет отправлен на GitHub (он в `.gitignore`)

✅ Убедитесь, что:
- Все секретные ключи находятся в `.env` файлах
- `.env` файлы добавлены в `.gitignore`
- `bot/.env.example` содержит примеры без реальных ключей

## Если возникли проблемы

### Ошибка "remote origin already exists"
```bash
# Удалите существующий remote
git remote remove origin

# Добавьте заново
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
```

### Ошибка при push (конфликт)
```bash
# Сначала получите изменения с сервера
git pull origin main --rebase

# Затем отправьте снова
git push
```

### Отмена последнего коммита (если ещё не отправили)
```bash
git reset --soft HEAD~1
```

---

**После успешной отправки ваш код будет доступен на GitHub!** 🎉

