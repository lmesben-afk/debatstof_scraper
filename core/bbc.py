"""BBC live coverage can appear as a front-page card without an RSS item."""
import logging
import re
import time
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


HOME = 'https://www.bbc.com/'


def live_url(href):
    try:
        parts = urlsplit(urljoin(HOME, href))
    except ValueError:
        return ''
    if parts.hostname not in ('bbc.com', 'www.bbc.com', 'bbc.co.uk', 'www.bbc.co.uk'):
        return ''
    if re.fullmatch(r'/news/live/[\w-]+/?', parts.path):
        return 'https://www.bbc.com' + parts.path.rstrip('/')
    return ''


def supplement(items, fetch, status):
    """Keep regular RSS articles plus one active news liveblog in homepage order."""
    result = [item for item in items if not live_url(item['url'])]
    status['lead'] = ''
    try:
        front = BeautifulSoup(fetch(HOME), 'lxml')
        if not front.select_one('a[href*="/news/"]'):
            raise ValueError('No news links on BBC homepage')
    except Exception:
        logging.warning('Kunne ikke læse BBC-forsiden')
        status['bbc'] = 'bbc.com kunne ikke læses'
        return result

    status['bbc'] = 'Ingen aktiv nyhedsliveblog fundet på bbc.com'
    for link in (front.find('main') or front).select('a[href]'):
        url = live_url(link['href'])
        if not url or link.find_parent(['nav', 'footer']):
            continue
        card = link.find_parent('article') or link
        if any(live_url(a['href']) != url for a in card.select('a[href]')):
            card = link
        heading = card.select_one('h1,h2,h3,[data-testid="card-headline"]')
        label = link.get('aria-label', '')
        badge = card.select_one('[data-testid*="live"],[aria-label="Live" i]')
        title = (heading or link).get_text(' ', strip=True) or label
        if not (badge or card.find(string=re.compile(r'^\s*live\s*$', re.I))
                or re.match(r'^live\b', title, re.I) or re.match(r'^live\b', label, re.I)):
            continue
        title = re.sub(r'^live\b[\s:–-]*', '', title, flags=re.I)
        if not title:
            continue
        summary = card.find('p')
        teaser = summary.get_text(' ', strip=True) if summary else ''
        status['lead'] = 'live:' + url
        status['bbc'] = 'Viser den første aktive nyhedsliveblog på bbc.com'
        result.append(dict(guid=status['lead'], url=url, title=title, teaser=teaser[:1000],
                           published_at=int(time.time())))
        break
    return result
