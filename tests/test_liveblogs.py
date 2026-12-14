import os
import tempfile
import unittest
from unittest.mock import patch

from core import rss
from core.liveblogs import PAGES

SOURCE = 'BBC World'
FEED = rss.SOURCES['international'][SOURCE]
URL = 'https://www.bbc.com/news/live/election'
BLOG = b'''<h1>Election results</h1><script type="application/ld+json">
{"@type":"LiveBlogPosting","datePublished":"2026-10-25T10:00:00Z",
"liveBlogUpdate":[{"datePublished":"2026-10-25T23:10:00Z"}]}</script>'''


class LiveTests(unittest.TestCase):
    def test_midnight_and_duplicates(self):
        pages = {FEED: b'<rss><channel/></rss>', PAGES[SOURCE]:
                 b'<a href="/news/live/election#first">Live</a>', URL: BLOG}
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, RSS_DB_PATH=folder+'/rss.db'), \
                patch.object(rss, 'today', return_value='2026-10-26'), \
                patch.dict(rss.SOURCES, international={SOURCE: FEED}), \
                patch.object(rss, 'fetch', side_effect=pages.__getitem__):
            rss.initialize()
            rss.claim_refresh('international')
            rss.refresh('international')
            rows = rss.view('international', SOURCE)[0]
            self.assertEqual([r['title'] for r in rows], ['Election results'])
            pages[FEED] = ('<rss><channel>' + ''.join(
                f'<item><link>{URL}#{i}</link><title>Update {i}</title></item>'
                for i in range(2)) + '</channel></rss>').encode()
            pages[URL] = BLOG.replace(b'Election results', b'Final results')
            rss.refresh('international')
            rows = rss.view('international', SOURCE)[0]
            self.assertEqual([(r['title'], r['url']) for r in rows], [('Final results', URL)])

    def test_frontpage_failure_keeps_feed(self):
        feed = b'<rss><item><link>https://www.bbc.com/story</link><description>Text</description></item></rss>'
        with patch.object(rss, 'fetch', side_effect=[feed, TimeoutError()]):
            self.assertEqual(rss.collect_source(FEED), rss.parse_feed(feed))
