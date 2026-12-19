import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

MAX_CHANNELS = 20
MAX_POSTS = 500
MAX_PAGES = 60
MAX_HTML = 3_000_000
MAX_BODY = 5_000_000
UA = 'TelegramChannelScraper/1.0 (Apify Actor; reads public t.me/s previews)'

USERNAME_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_]{4,31}$')
URL_RE = re.compile(r'^(?:https?://)?(?:www\.)?(?:t|telegram)\.me/(?:s/)?([^/?#\s]+)(?:/\d+)?/?(?:\?.*)?$', re.I)
BG_RE = re.compile(r'''url\(\s*["']?([^"')]+)''')
COUNT_RE = re.compile(r'^([\d.,\s]+)\s*([kmb]?)$', re.I)
MULT = {'': 1, 'k': 1_000, 'm': 1_000_000, 'b': 1_000_000_000}


class _FetchError(Exception):
    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


def _count(text):
    if not text:
        return None
    m = COUNT_RE.match(text.strip())
    if not m:
        return None
    try:
        num = float(m.group(1).replace(' ', '').replace(',', ''))
    except ValueError:
        return None
    return int(round(num * MULT[m.group(2).lower()]))


def _clean_text(el):
    for br in el.find_all('br'):
        br.replace_with('\n')
    return el.get_text().strip()


def _parse_dt(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _normalize(raw):
    s = raw.strip()
    m = URL_RE.match(s)
    name = m.group(1) if m else s.lstrip('@')
    return name if USERNAME_RE.match(name) else None


def _parse_info(soup):
    if soup.select_one('.tgme_channel_info') is None:
        return None
    title_el = soup.select_one('.tgme_channel_info_header_title')
    desc_el = soup.select_one('.tgme_channel_info_description')
    subs = None
    for c in soup.select('.tgme_channel_info_counter'):
        v = c.select_one('.counter_value')
        t = c.select_one('.counter_type')
        if v is not None and t is not None and t.get_text().strip().lower().startswith('subscriber'):
            subs = _count(v.get_text())
    return {
        'title': title_el.get_text().strip() if title_el else None,
        'description': _clean_text(desc_el) if desc_el else None,
        'subscribers': subs,
    }


def _parse_messages(soup):
    out = []
    for msg in soup.select('div.tgme_widget_message[data-post]'):
        parts = msg.get('data-post', '').split('/')
        if len(parts) != 2 or not parts[1].isdigit():
            continue
        post_id = int(parts[1])
        text_el = msg.select_one('.tgme_widget_message_text')
        links = []

        def add(href):
            if href and href.startswith(('http://', 'https://')) and href not in links:
                links.append(href)

        if text_el is not None:
            for a in text_el.find_all('a', href=True):
                add(a['href'])
        preview = msg.select_one('a.tgme_widget_message_link_preview')
        if preview is not None:
            add(preview.get('href'))
        text = _clean_text(text_el) if text_el is not None else ''
        views_el = msg.select_one('.tgme_widget_message_views')
        time_el = msg.select_one('a.tgme_widget_message_date time')
        dt = _parse_dt(time_el.get('datetime') if time_el else None)
        media = []
        photo_wraps = msg.select('a.tgme_widget_message_photo_wrap')
        for a in photo_wraps:
            m = BG_RE.search(a.get('style', ''))
            if m and m.group(1) not in media:
                media.append(m.group(1))
        videos = msg.select('video')
        for v in videos:
            if v.get('src') and v['src'] not in media:
                media.append(v['src'])
        has_video = bool(videos) or msg.select_one('.tgme_widget_message_video_wrap') is not None
        out.append({
            '_id': post_id,
            '_dt': dt,
            'postId': post_id,
            'url': f'https://t.me/{parts[0]}/{post_id}',
            'date': dt.isoformat() if dt else None,
            'text': text,
            'views': _count(views_el.get_text()) if views_el else None,
            'links': links,
            'mediaUrls': media,
            'hasPhoto': bool(photo_wraps),
            'hasVideo': has_video,
        })
    return out


def _row(status, username, info, message=None, post=None):
    info = info or {}
    row = {
        'status': status,
        'channel': username,
        'channelUrl': None if status == 'invalid_input' else f'https://t.me/{username}',
        'channelTitle': info.get('title'),
        'channelDescription': info.get('description'),
        'channelSubscribers': info.get('subscribers'),
        'postId': None,
        'url': None,
        'date': None,
        'text': None,
        'views': None,
        'links': [],
        'mediaUrls': [],
        'hasPhoto': False,
        'hasVideo': False,
        'message': message,
    }
    if post:
        for k, v in post.items():
            if not k.startswith('_'):
                row[k] = v
    return row


def _rows(username, info, posts):
    if posts:
        return [_row('ok', username, info, None, p) for p in posts]
    return [_row('no_posts', username, info, 'Channel found, but no posts matched the filters')]


def _fetch(username, before):
    url = f'https://t.me/s/{username}'
    if before:
        url += f'?before={before}'
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en'})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read(MAX_BODY).decode('utf-8', 'replace')
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise _FetchError('rate_limited', 'Telegram returned HTTP 429 (too many requests); stopped without retrying')
        if exc.code == 404:
            raise _FetchError('not_found', 'Channel not found (HTTP 404)')
        raise _FetchError('fetch_failed', f'Telegram returned HTTP {exc.code}')
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise _FetchError('fetch_failed', f'Request failed: {exc.__class__.__name__}')


def _scrape(username, max_posts, cutoff, html):
    posts, info, before, pages = [], None, None, 0
    while True:
        pages += 1
        if pages > 1:
            time.sleep(1.0)
        try:
            page = html if html else _fetch(username, before)
        except _FetchError as exc:
            limited = exc.kind == 'rate_limited'
            if not posts and pages == 1:
                return [_row(exc.kind, username, None, str(exc))], limited
            return _rows(username, info, posts), limited
        soup = BeautifulSoup(page, 'html.parser')
        if pages == 1:
            info = _parse_info(soup)
        msgs = _parse_messages(soup)
        if pages == 1 and info is None and not msgs:
            return [_row('not_found', username, None, 'Channel not found, or it has no public web preview (t.me/s/)')], False
        if not msgs:
            break
        msgs.sort(key=lambda m: m['_id'], reverse=True)
        reached = False
        for m in msgs:
            if cutoff and m['_dt'] and m['_dt'] < cutoff:
                reached = True
                continue
            posts.append(m)
            if len(posts) >= max_posts:
                break
        min_id = msgs[-1]['_id']
        if reached or len(posts) >= max_posts or html or pages >= MAX_PAGES or min_id <= 1 or (before and min_id >= before):
            break
        before = min_id
    return _rows(username, info, posts), False


def _int(data, key, default, lo, hi):
    v = data.get(key)
    if v is None:
        return default
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, bool) or not isinstance(v, int) or v < lo or v > hi:
        raise ValueError(f'"{key}" must be an integer between {lo} and {hi}')
    return v


def run(data: dict) -> list[dict]:
    channels = data.get('channels')
    if not isinstance(channels, list) or not channels:
        raise ValueError('"channels" must be a non-empty list of channel usernames or t.me links')
    if len(channels) > MAX_CHANNELS:
        raise ValueError(f'"channels" can contain at most {MAX_CHANNELS} entries')
    for c in channels:
        if not isinstance(c, str) or not c.strip():
            raise ValueError('every entry in "channels" must be a non-empty string')
    max_posts = _int(data, 'maxPostsPerChannel', 20, 1, MAX_POSTS)
    last_days = _int(data, 'lastDays', 0, 0, 3650)
    since = data.get('sinceDate') or ''
    if not isinstance(since, str):
        raise ValueError('"sinceDate" must be a string in YYYY-MM-DD format')
    cutoff = None
    if since.strip():
        try:
            cutoff = datetime.strptime(since.strip(), '%Y-%m-%d').replace(tzinfo=timezone.utc)
        except ValueError:
            raise ValueError('"sinceDate" must be a date in YYYY-MM-DD format')
    if last_days:
        c2 = datetime.now(timezone.utc) - timedelta(days=last_days)
        cutoff = c2 if cutoff is None else max(cutoff, c2)
    html = data.get('html') or ''
    if not isinstance(html, str):
        raise ValueError('"html" must be a string')
    if len(html) > MAX_HTML:
        raise ValueError(f'"html" is longer than {MAX_HTML} characters')
    if html.strip() and len(channels) != 1:
        raise ValueError('"html" can only be used with exactly one entry in "channels"')
    html = html if html.strip() else ''

    rows, limited, seen, fetched = [], False, set(), 0
    for raw in channels:
        name = _normalize(raw)
        if name is None:
            rows.append(_row('invalid_input', raw.strip()[:100], None,
                             'Not a valid public channel. Use a username (5-32 letters, digits, underscores) or a t.me/username link; invite links are not supported'))
            continue
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        if limited:
            rows.append(_row('rate_limited', name, None, 'Skipped because Telegram rate-limited an earlier request'))
            continue
        if not html and fetched:
            time.sleep(1.0)
        fetched += 1
        result, limited = _scrape(name, max_posts, cutoff, html)
        rows.extend(result)
    return rows
