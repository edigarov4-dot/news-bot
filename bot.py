import os
import sqlite3
import sys
import time
from pathlib import Path

import requests

import bot_new

CHANNEL = '@YourNewsGames'
FEEDS = {
    'PC Gamer': 'https://www.pcgamer.com/rss/',
    'GameSpot': 'https://www.gamespot.com/feeds/news/',
    'Eurogamer': 'https://www.eurogamer.net/feed',
    'IGN': 'https://www.ign.com/rss/v2/articles/feed?categories=news',
    'StopGame': 'https://stopgame.ru/rss/news.xml',
}
DB_PATH = Path(__file__).resolve().parent / 'news.sqlite3'


def check(db, token):
    bot_new.CHANNEL = CHANNEL
    for source, feed_url in FEEDS.items():
        try:
            entries = bot_new.read_feed(feed_url)
        except requests.RequestException as err:
            print(f'{source}: {err}', flush=True)
            continue

        items = []
        for entry in entries:
            url = bot_new.web_url(entry.get('link'))
            title = ' '.join(entry.get('title', '').split())
            if url and title:
                items.append((entry, url, title))

        if not items:
            print(f'{source}: нет записей, проверю позже.', flush=True)
            continue

        # Первый запуск для источника — запоминаем всё, ничего не шлём
        if not db.execute('SELECT 1 FROM feeds WHERE name=?', (source,)).fetchone():
            with db:
                db.executemany(
                    'INSERT OR IGNORE INTO seen(url) VALUES (?)',
                    [(url,) for _, url, _ in items],
                )
                db.execute('INSERT INTO feeds(name) VALUES (?)', (source,))
            print(f'{source}: старые новости пропущены.', flush=True)
            continue

        for entry, url, title in reversed(items):
            if db.execute('SELECT 1 FROM seen WHERE url=?', (url,)).fetchone():
                continue

            try:
                translated = title if source == 'StopGame' else bot_new.translate_title(title)
            except bot_new.TranslationError as err:
                print(f'{source}: {err} Новость не отправлена.', flush=True)
                continue

            photo = bot_new.rss_image(entry, url) or bot_new.article_image(url, feed_url)
            if not photo:
                print('У этой новости не нашлось фото. Будет отправлен текст с короткой ссылкой.', flush=True)

            try:
                bot_new.send(token, bot_new.caption(translated, source, url), photo, url)
            except RuntimeError as err:
                print(f'{source}: {err}', flush=True)
                return

            with db:
                db.execute('INSERT OR IGNORE INTO seen(url) VALUES (?)', (url,))
            print(f'Опубликовано: {translated}', flush=True)
            time.sleep(4)


def main():
    if '--test-translation' in sys.argv:
        print(bot_new.translate_title('The game received a new update'))
        return

    token = os.environ.get('TG_TOKEN', '').strip()
    if not token:
        sys.exit('Переменная TG_TOKEN не задана.')

    if '--test' in sys.argv:
        bot_new.CHANNEL = CHANNEL
        bot_new.send(token, '🎮 Проверка связи: новостной бот подключён.')
        print('Тестовый пост отправлен.')
        return

    db = sqlite3.connect(DB_PATH)
    try:
        db.executescript(
            'CREATE TABLE IF NOT EXISTS seen(url TEXT PRIMARY KEY);'
            'CREATE TABLE IF NOT EXISTS feeds(name TEXT PRIMARY KEY);'
        )
        print(f'Бот запущен для {CHANNEL}.', flush=True)
        while True:
            check(db, token)
            time.sleep(300)
    finally:
        db.close()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Бот остановлен.')
    except (RuntimeError, sqlite3.Error) as err:
        sys.exit(str(err))