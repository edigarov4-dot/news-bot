import html
import re
from urllib.parse import urlsplit

import feedparser
import requests

CHANNEL = '@YourNewsGames'

FEEDS = {
    # Игры (англ.)
    'PC Gamer': 'https://www.pcgamer.com/rss/',
    'GameSpot': 'https://www.gamespot.com/feeds/news/',
    'Eurogamer': 'https://www.eurogamer.net/feed',
    'IGN': 'https://www.ign.com/rss/v2/articles/feed?categories=news',

    # Игры (рус.)
    'StopGame': 'https://stopgame.ru/rss/news.xml',
    'Игромания': 'https://www.igromania.ru/rss/news.xml',
    'iXBT Games': 'https://ixbt.games/export/rss.xml',
    'Shazoo': 'https://shazoo.ru/feed/rss',
    'VGTimes': 'https://vgtimes.ru/rss.xml',

    # Гаджеты и технологии (рус.)
    '4PDA': 'https://4pda.to/feed/',
    'Mobile-review': 'https://mobile-review.com/all/feed/',
    '3DNews': 'https://3dnews.ru/news/rss/',
    'iXBT': 'http://www.ixbt.com/export/news.rss',
    'Ferra': 'https://ferra.ru/export/news-rss.xml',
    'Trashbox': 'https://trashbox.ru/feed/news/',
}

RUSSIAN_SOURCES = {
    'StopGame', 'Игромания', 'iXBT Games', 'Shazoo', 'VGTimes',
    '4PDA', 'Mobile-review', '3DNews', 'iXBT', 'Ferra', 'Trashbox',
}


class TranslationError(RuntimeError):
    pass


def read_feed(feed_url):
    r = requests.get(
        feed_url,
        headers={'User-Agent': 'YourNewsGamesBot/1.0 (RSS reader)'},
        timeout=25,
    )
    r.raise_for_status()
    return feedparser.parse(r.content).entries


def web_url(link):
    link = (link or '').strip()
    return link if urlsplit(link).scheme in ('http', 'https') and len(link) < 2000 else None


def translate_title(title):
    if len(title.encode('utf-8')) > 500:
        title = title.encode('utf-8')[:497].decode('utf-8', errors='ignore').rstrip() + '…'
    try:
        r = requests.get(
            'https://api.mymemory.translated.net/get',
            params={'q': title, 'langpair': 'en|ru'},
            timeout=25,
        )
    except requests.RequestException:
        raise TranslationError('MyMemory: не удалось подключиться.') from None
    if r.status_code == 429:
        raise TranslationError('MyMemory: достигнут лимит запросов.')
    if r.status_code != 200:
        raise TranslationError(f'MyMemory: ошибка HTTP {r.status_code}.')
    try:
        data = r.json()
        status = str(data['responseStatus'])
        if status != '200' or data.get('quotaFinished') is True:
            raise TranslationError(f'MyMemory: перевод недоступен (статус {status}).')
        translated = ' '.join(data['responseData']['translatedText'].split())
    except (KeyError, TypeError, ValueError, AttributeError):
        raise TranslationError('MyMemory: неожиданный ответ.') from None
    if not re.search(r'[А-Яа-яЁё]', translated) or translated.casefold() == title.casefold():
        raise TranslationError('MyMemory: русский перевод не получен.')
    return translated


def translate_long(text):
    """Переводит длинный текст, разбивая его на куски по ~450 байт."""
    if not text:
        return ''
    parts = []
    current = ''
    for word in text.split():
        candidate = (current + ' ' + word).strip()
        if len(candidate.encode('utf-8')) > 450 and current:
            parts.append(current)
            current = word
        else:
            current = candidate
    if current:
        parts.append(current)

    translated_parts = []
    for part in parts:
        try:
            translated_parts.append(translate_title(part))
        except TranslationError:
            translated_parts.append(part)
    return ' '.join(translated_parts)


def entry_summary(entry):
    raw = entry.get('summary') or entry.get('description') or ''
    raw = re.sub(r'<[^>]+>', ' ', raw)
    raw = html.unescape(raw)
    return ' '.join(raw.split())


def rss_image(entry, url):
    for key in ('media_content', 'media_thumbnail'):
        for m in entry.get(key, []) or []:
            if m.get('url'):
                return m['url']
    for enc in entry.get('enclosures', []) or []:
        if enc.get('type', '').startswith('image/') and enc.get('href'):
            return enc['href']
    return None


def article_image(article_url, feed_url):
    try:
        r = requests.get(article_url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=25)
        r.raise_for_status()
    except requests.RequestException:
        return None
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', r.text)
    if not m:
        m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', r.text)
    return m.group(1) if m else None


def caption(translated, source, url, summary=''):
    text = html.escape(translated)
    if summary:
        text = f'{text}\n\n{html.escape(summary)}'
    safe_url = html.escape(url or '', quote=True)
    safe_source = html.escape(source)
    text = f'{text}\n\nИсточник: <a href="{safe_url}">{safe_source}</a>'
    return text[:1024]


def send(token, text, photo=None, url=None):
    if photo:
        payload = {
            'chat_id': CHANNEL,
            'photo': photo,
            'caption': text[:1024],
            'parse_mode': 'HTML',
        }
        r = requests.post(
            f'https://api.telegram.org/bot{token}/sendPhoto',
            json=payload,
            timeout=25,
        )
    else:
        r = requests.post(
            f'https://api.telegram.org/bot{token}/sendMessage',
            json={'chat_id': CHANNEL, 'text': text[:4096], 'parse_mode': 'HTML'},
            timeout=25,
        )
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError('Telegram: неожиданный ответ.') from None
    if not isinstance(data, dict) or not data.get('ok'):
        raise RuntimeError(f'Telegram: не удалось отправить (HTTP {r.status_code}, {data})')
    return data
