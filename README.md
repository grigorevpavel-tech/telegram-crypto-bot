# Telegram Crypto News Bot

Бот для публикации крипто-новостей в Telegram-канал каждые 60 минут.

## Features

- Автоматический сбор новостей из крипто-источников
- Выбор самой значимой новости через YandexGPT
- Публикация в Telegram-канал
- Дедупликация новостей через SQLite

## Деплой на Bothost через архив

1. Заархивируй папку проекта в .zip
2. Зайди на https://bothost.ru/create-bot.php
3. Выбери "Загрузка из архива"
4. Загрузи .zip файл
5. Укажи главный файл: `bot.py`
6. Добавь переменные окружения в панели Bothost:
   - `BOT_TOKEN` = токен от @BotFather
   - `CHANNEL_ID` = @haipehodl
   - `DB_PATH` = /data/bot_database.db
7. Запусти бота

## Local Development

```bash
pip install -r requirements.txt
cp .env.example .env
# Отредактируйте .env с вашими ключами
python bot.py
```

## Files Structure

- `bot.py` - основной код бота
- `requirements.txt` - зависимости Python
- `.env.example` - пример конфигурации
- `bot_database.db` - база данных (создается автоматически)