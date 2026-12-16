import json
import os
import sys
import time
from pathlib import Path

import requests

import bot_new

CHANNEL = '@YourNewsGames'
FEEDS = bot_new.FEEDS
RUSSIAN_SOURCES = bot_new.RUSSIAN_SOURCES

MAX_POSTS_PER_RUN = 5
SEEN_PATH = Path(__file__).resolve().parent / 'seen.json'
MAX_SEEN = 2000


def load_seen():
    if not SEEN_PATH.exists():
        return set()
    try:
        data = json.loads(SEEN_PATH.read_text(encoding='utf-8'))
        if isinstance(data, list):
            return set(data)
    except (ValueError, OSError):
        pass
    return set()


def save_seen(seen):
    # оставляем последние MAX_SEEN ссылок, чтобы файл не разрастался
    items = list(seen)[-MAX_SEEN:]
    SEEN_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )


def check(token):
    bot_new.CHANNEL = CHANNEL
    seen = load_seen()
    posted = 0

    for source, feed_url in FEEDS.items():
        if posted >= MAX_POSTS_PER_RUN:
            print(f'Достигнут лимит {MAX_POSTS_PER_RUN} постов за запуск.', flush=True)
            break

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
            print(f'{source}: нет записей.', flush=True)
            continue

        # ищем первую новость с этого источника, которую ещё не отправляли
        for entry, url, title in items:
            if url in seen:
                continue

            if source in RUSSIAN_SOURCES:
                translated_title = title
                summary = bot_new.entry_summary(entry)
            else:
                try:
                    translated_title = bot_new.translate_title(title)
                except bot_new.TranslationError as err:
                    print(f'{source}: {err}', flush=True)
                    continue

                raw_summary = bot_new.entry_summary(entry)
                summary = bot_new.translate_long(raw_summary) if raw_summary else ''

            photo = bot_new.rss_image(entry, url) or bot_new.article_image(url, feed_url)
            caption = bot_new.caption(translated_title, source, url, summary)

            try:
                bot_new.send(token, caption, photo, url)
            except RuntimeError as err:
                print(f'{source}: {err}', flush=True)
                return

            seen.add(url)
            posted += 1
            print(f'Опубликовано: {translated_title}', flush=True)
            time.sleep(4)
            break  # с одного источника — максимум одну новость за запуск

    save_seen(seen)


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

    print(f'Запуск для {CHANNEL}.', flush=True)
    check(token)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Бот остановлен.')
    except RuntimeError as err:
        sys.exit(str(err))
