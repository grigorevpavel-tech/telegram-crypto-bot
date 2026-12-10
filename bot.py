"""
Telegram Crypto News Bot
Публикует одну самую значимую крипто-новость каждые 20 минут
"""

import asyncio
import logging
import os
import re
import sqlite3
from datetime import datetime
from typing import Optional, List, Dict

import aiofiles
import feedparser
import requests
from aiogram import Bot, Dispatcher, types
from aiogram.types import InputMediaPhoto
from dotenv import load_dotenv

# Загружаем переменные из .env файла
load_dotenv()

# Настройка логирования
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Конфигурация из переменных окружения
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
CHANNEL_ID = os.getenv("CHANNEL_ID", "")
RSS_FEEDS = os.getenv("RSS_FEEDS", "").split(",")
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY", "")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID", "")
DB_PATH = os.getenv("DB_PATH", "bot_database.db")

# Инициализация бота
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


def init_database():
    """Инициализация базы данных"""
    # Создаем директорию для БД, если путь содержит папку
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS published_news (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT UNIQUE,
            link TEXT,
            published_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


def is_news_published(title: str) -> bool:
    """Проверка, публиковалась ли новость"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM published_news WHERE title = ?", (title,))
    result = cursor.fetchone()
    conn.close()
    return result is not None


def mark_news_as_published(title: str, link: str):
    """Отметить новость как опубликованную"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR IGNORE INTO published_news (title, link, published_at) VALUES (?, ?, ?)",
        (title, link, datetime.now())
    )
    conn.commit()
    conn.close()


def fetch_news_from_rss() -> List[Dict]:
    """Получить новости из RSS-лент"""
    all_news = []
    
    for feed_url in RSS_FEEDS:
        if not feed_url.strip():
            continue
            
        try:
            feed = feedparser.parse(feed_url.strip())
            for entry in feed.entries[:10]:  # Берем последние 10 новостей из каждого источника
                news_item = {
                    'title': entry.title,
                    'link': entry.link,
                    'summary': entry.get('summary', ''),
                    'published': entry.get('published', ''),
                    'image': extract_image_from_entry(entry)
                }
                
                # Проверяем, не публиковалась ли уже эта новость
                if not is_news_published(news_item['title']):
                    all_news.append(news_item)
                    
        except Exception as e:
            logger.error(f"Ошибка при парсинге RSS {feed_url}: {e}")
    
    return all_news


def extract_image_from_entry(entry) -> Optional[str]:
    """Извлечь изображение из записи RSS"""
    # Пробуем найти изображение в разных полях
    image_url = None
    
    # Проверка enclosure (часто содержит изображение)
    if hasattr(entry, 'enclosures') and entry.enclosures:
        for enclosure in entry.enclosures:
            if getattr(enclosure, 'type', '').startswith('image/'):
                image_url = enclosure.href
                break
    
    # Проверка media:content
    if not image_url and hasattr(entry, 'media_content'):
        for media in entry.media_content:
            if getattr(media, 'type', '').startswith('image/'):
                image_url = media.url
                break
    
    # Проверка summary на наличие img тегов
    if not image_url and entry.get('summary'):
        img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', entry.summary)
        if img_match:
            image_url = img_match.group(1)
    
    return image_url


async def select_best_news(news_list: List[Dict]) -> Optional[Dict]:
    """Выбрать самую значимую новость (пока — первая из списка)"""
    if not news_list:
        return None
    
    # Пока берём первую свежую новость
    # Позже можно добавить YandexGPT для умного выбора
    return news_list[0]


async def format_news_post(news_item: Dict) -> str:
    """Форматировать новость для поста"""
    title = news_item['title']
    link = news_item['link']
    summary = news_item.get('summary', '')
    
    # Очищаем summary от HTML тегов
    summary = re.sub(r'<[^>]+>', '', summary)
    summary = summary[:500] + "..." if len(summary) > 500 else summary
    
    post_text = f"""
🚨 {title}

{summary}

🔗 Читать полностью: {link}

#криптовалюта #новости #bitcoin #ethereum
""".strip()
    
    return post_text


async def post_to_channel(news_item: Dict):
    """Опубликовать новость в канал"""
    try:
        post_text = await format_news_post(news_item)
        
        # Если есть изображение, публикуем с фото
        if news_item.get('image'):
            try:
                # Проверяем длину подписи (макс 1024 символа в Telegram)
                caption = post_text[:1024] if len(post_text) > 1024 else post_text
                await bot.send_photo(CHANNEL_ID, photo=news_item['image'], caption=caption)
            except Exception as e:
                logger.warning(f"Не удалось отправить фото: {e}, отправляем только текст")
                await bot.send_message(CHANNEL_ID, text=post_text)
        else:
            # Публикуем только текст
            await bot.send_message(CHANNEL_ID, text=post_text)
        
        # Отмечаем новость как опубликованную
        mark_news_as_published(news_item['title'], news_item['link'])
        logger.info(f"Опубликована новость: {news_item['title']}")
        
    except Exception as e:
        logger.error(f"Ошибка при публикации в канал: {e}")


async def news_worker():
    """Основной worker для публикации новостей"""
    # Ждём первый интервал перед первым запуском
    await asyncio.sleep(1200)
    
    while True:
        try:
            logger.info("Поиск новых новостей...")
            
            # Получаем новости из RSS
            news_list = fetch_news_from_rss()
            
            if not news_list:
                logger.info("Новые новости не найдены")
                await asyncio.sleep(1200)  # Ждем 20 минут
                continue
            
            # Выбираем лучшую новость
            best_news = await select_best_news(news_list)
            
            if best_news:
                # Публикуем в канал
                await post_to_channel(best_news)
            else:
                logger.info("Не удалось выбрать новость для публикации")
            
            # Ждем следующий цикл (20 минут)
            await asyncio.sleep(1200)
            
        except Exception as e:
            logger.error(f"Ошибка в news_worker: {e}")
            await asyncio.sleep(300)  # Ждем 5 минут при ошибке


async def main():
    """Главная функция"""
    logger.info("Запуск бота...")
    
    # Инициализация базы данных
    init_database()
    
    # Запуск worker'а для новостей
    asyncio.create_task(news_worker())
    
    # Запуск бота
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())