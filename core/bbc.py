"""BBC live coverage can appear as a front-page card without an RSS item."""
import logging
import re
import time
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from core.liveblogs import coverage

HOME = 'https://www.bbc.com/'
PAGES = (HOME, 'https://www.bbc.com/news/world', 'https://www.bbc.com/news',
         'https://www.bbc.co.uk/news/world')


def live_url(href):
    try:
        parts = urlsplit(urljoin(PAGES[0], href))
    except ValueError:
        return ''
    if parts.hostname not in ('bbc.com', 'www.bbc.com', 'bbc.co.uk', 'www.bbc.co.uk'):
        return ''
    if re.fullmatch(r'/news/live/[\w-]+/?', parts.path):
        return 'https://www.bbc.com' + parts.path.rstrip('/')
    return ''


def supplement(items, fetch, timestamp, text, status):
    cards = {}
    loaded = 0
    homepage = set()
    home_read = False
    for page in PAGES:
        try:
            front = BeautifulSoup(fetch(page), 'lxml')
            if not front.select_one('a[href*="/news/"]'):
                continue
            loaded += 1
            home_read |= page == HOME
            for link in front.select('a[href]'):
                url = live_url(link['href'])
                if not url:
                    continue
                card = link.find_parent('article') or link
                if len({a['href'] for a in card.select('a[href]')}) > 1:
                    card = link
                heading = card.select_one('h1,h2,h3,[data-testid="card-headline"]')
                label = card.get_text(' ', strip=True) + ' ' + link.get('aria-label', '')
                title = (heading or link).get_text(' ', strip=True) or link.get('aria-label', '')
                active = bool(re.search(r'\blive\b', label, re.I) or card.select_one('[data-testid*="live"]'))
                title = re.sub(r'^live\b[\s:–-]*', '', title, flags=re.I)
                if page == HOME and active and title:
                    homepage.add(url)
                if url not in cards or (title and (not cards[url][0] or (active and not cards[url][1]))):
                    cards[url] = (title, active and bool(title))
        except Exception:
            logging.warning('BBC-forside kunne ikke læses: %s', page)
    for item in items:
        url = live_url(item['url'])
        if url:
            cards.setdefault(url, (item['title'], False))

    result = list(items)
    missing = 0
    ordered = sorted(cards, key=lambda u: (u not in homepage, not cards[u][1]))
    for url in ordered[:8]:
        title, active = cards[url]
        front_title = title if url in homepage else ''
        matches = [i for i in items if live_url(i['url']) == url]
        dates = [i['published_at'] for i in matches]
        teaser = next((i['teaser'] for i in matches if i['teaser']), '')
        try:
            soup = BeautifulSoup(fetch(url), 'lxml')
            blog = coverage(soup)
            heading = soup.find('h1')
            meta = soup.select_one('meta[property="og:title"]')
            title = text(blog.get('headline') or (heading and heading.get_text(' ', strip=True))
                         or (meta and meta.get('content')) or title)
            desc = soup.select_one('meta[property="og:description"],meta[name="description"]')
            teaser = text(blog.get('description') or (desc and desc.get('content')) or teaser)
            values = [blog.get('dateModified'), blog.get('datePublished')]
            updates = blog.get('liveBlogUpdate') or []
            if isinstance(updates, dict):
                updates = [updates]
            values.extend(u.get('datePublished') for u in updates if isinstance(u, dict))
            values.extend(m.get('content') for m in soup.select('meta[property="article:modified_time"],meta[property="article:published_time"]'))
            values.extend(t['datetime'] for t in soup.select('main time[datetime], article time[datetime]'))
            dates.extend(timestamp(d) for d in values if isinstance(d, str))
            if blog.get('coverageEndTime') and 0 < timestamp(blog['coverageEndTime']) <= time.time():
                active = False
        except Exception:
            logging.warning('BBC-liveblog kunne ikke læses: %s', url)
        if active and front_title:
            title = front_title
        if active and title:
            dates.append(int(time.time()))
        latest = max(dates, default=0)
        if not latest or not title:
            missing += 1
            continue
        result = [i for i in result if i not in matches]
        result.append(dict(guid='live:' + url, url=url, title=title, teaser=teaser[:1000],
                           published_at=latest))
    home_status = f'bbc.com læst (aktive liveblogs: {len(homepage)})' if home_read else 'bbc.com kunne ikke læses'
    status['bbc'] = (f'{home_status} · {loaded} af {len(PAGES)} BBC-sider læst · {len(cards)} live-links fundet'
                     f' · {missing + max(0, len(cards)-8)} uden brugbare data eller ikke undersøgt')
    return result
