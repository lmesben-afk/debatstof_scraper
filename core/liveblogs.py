"""Find the main live coverage page, including stories absent from RSS."""
import json
import logging
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

PAGES = {
    'BBC World': 'https://www.bbc.com/news/world',
    'POLITICO Europe': 'https://www.politico.eu/',
    'The Guardian World': 'https://www.theguardian.com/world',
    'NYTimes World': 'https://www.nytimes.com/section/world',
    'Sky News World': 'https://news.sky.com/world',
    'NRK Toppsaker': 'https://www.nrk.no/',
    'SVT Nyheter Väst': 'https://www.svt.se/nyheter/lokalt/vast',
    'VG Nyheter': 'https://www.vg.no/nyheter',
    'Aftenposten': 'https://www.aftenposten.no/',
}


def main_url(page, href):
    url = urlsplit(urljoin(page, href))
    if url.scheme not in ('http', 'https') or url.netloc.removeprefix('www.') != urlsplit(page).netloc.removeprefix('www.'):
        return ''
    return url._replace(fragment='', query='').geturl()


def candidate(url, title):
    return re.search(r'/(?:live(?:blog|updates)?|direkte|direktrapportering)(?:/|-|$)|-live(?:-updates)?$', urlsplit(url).path, re.I) or re.match(r'^(?:live|direkte|direkt|følg live)\b', title, re.I)


def coverage(soup):
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.get_text())
        except ValueError:
            continue
        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if isinstance(node, dict):
                if 'LiveBlogPosting' in str(node.get('@type', '')):
                    return node
                if isinstance(node.get('@graph'), list):
                    nodes.extend(node['@graph'])
    return {}


def supplement(source, articles, fetch, timestamp, text):
    page = PAGES[source]
    targets = {}
    try:
        front = BeautifulSoup(fetch(page), 'lxml')
        for link in front.select('a[href]'):
            url = main_url(page, link['href'])
            label = link.get_text(' ', strip=True)
            if url and candidate(url, label):
                targets.setdefault(url, [])
    except Exception:
        logging.warning('Kunne ikke hente liveoversigt for %s', source)
    for item in articles:
        url = main_url(page, item['url'])
        if url and (url in targets or candidate(url, item['title'])):
            targets.setdefault(url, []).append(item)

    result = list(articles)
    stories = {}
    for url, items in list(targets.items())[:6]:
        try:
            soup = BeautifulSoup(fetch(url), 'lxml')
            blog = coverage(soup)
            heading = soup.find('h1')
            title = text(blog.get('headline') or (heading and heading.get_text(' ', strip=True)))
            if not title or not (blog or candidate(url, title)):
                continue
            canonical = soup.select_one('link[rel="canonical"][href]')
            key = (canonical and main_url(page, canonical['href'])) or url
            dates = [blog.get('dateModified'), blog.get('datePublished')]
            updates = blog.get('liveBlogUpdate', [])
            if isinstance(updates, dict):
                updates = [updates]
            dates.extend(u.get('datePublished') for u in updates if isinstance(u, dict))
            dates.extend(m.get('content') for m in soup.select('meta[property="article:modified_time"], meta[property="article:published_time"]'))
            published = max([timestamp(d) for d in dates if isinstance(d, str)] +
                            [i['published_at'] for i in items] + [0])
            if not published:
                continue
            description = soup.select_one('meta[property="og:description"], meta[name="description"]')
            teaser = text(blog.get('description') or (description and description.get('content')))[:1000]
            story = dict(guid='live:' + key, url=key, title=title, teaser=teaser, published_at=published)
            if key not in stories or stories[key]['published_at'] < published:
                stories[key] = story
            result = [i for i in result if i not in items]
        except Exception:
            logging.warning('Kunne ikke læse liveblog %s', url)
    return result + list(stories.values())
