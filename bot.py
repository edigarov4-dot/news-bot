import os
import sys
import time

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


def check(token):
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
            print(f'{source}: нет записей.', flush=True)
            continue

        for entry, url, title in items[:2]:
            if source in ('StopGame', 'Игромания', 'DTF'):
                translated_title = title
                full_summary = bot_new.entry_summary(entry)

            else:
                try:
                    translated_title = bot_new.translate_title(title)
                except bot_new.TranslationError as err:
                    print(f'{source}: {err}', flush=True)
                    continue

                raw_summary = bot_new.entry_summary(entry)
                try:
                    full_summary = bot_new.translate_long(raw_summary) if raw_summary else ''
                except bot_new.TranslationError:
                    full_summary = ''

            photo = bot_new.rss_image(entry, url) or bot_new.article_image(url, feed_url)

            # 1. Фото + короткий заголовок + источник + кнопка «Читать»
            short_caption = bot_new.caption(translated_title, source, url, '')
            try:
                bot_new.send(token, short_caption, photo, url)
            except RuntimeError as err:
                print(f'{source}: {err}', flush=True)
                return

            # 2. Отдельное сообщение с полным текстом (если есть)
            if full_summary and full_summary.strip() != translated_title.strip():
                try:
                    bot_new.send(token, full_summary[:4096])
                except RuntimeError as err:
                    print(f'{source}: {err}', flush=True)
                    return

            print(f'Опубликовано: {translated_title}', flush=True)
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

    print(f'Запуск для {CHANNEL}.', flush=True)
    check(token)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Бот остановлен.')
    except RuntimeError as err:
        sys.exit(str(err))
