import os
import tempfile
import unittest
from unittest.mock import patch

from core import rss
from core.bbc import HOME

SOURCE = 'BBC World'
FEED = rss.SOURCES['international'][SOURCE]
URL = 'https://www.bbc.com/news/live/c6n0lj42850qt'
TITLE = "UK accuses Russia of cyber-attack on its energy sector, but Moscow says claims 'groundless'"
LEAD = f'<article><span>LIVE</span><a href="{URL}?page=1#post"><h2>{TITLE}</h2><p>Summary</p></a></article>'
OTHER = '<a href="/news/live/other"><span>LIVE</span><h2>Other</h2></a>'
NORMAL = '<a href="/news/articles/story">Story</a>'
RSS = b"""<rss><item><link>https://www.bbc.com/news/live/rss-only</link><title>Unrelated</title></item>
<item><link>https://www.bbc.com/news/articles/story</link><title>Story</title>
<description>Text</description><pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate></item></rss>"""


class LiveTests(unittest.TestCase):
    def test_only_first_active_homepage_story(self):
        pages = {FEED: RSS, HOME: ('<a href="/news/live/archive">Archive</a>' + LEAD + OTHER).encode()}
        with patch.object(rss, 'fetch', side_effect=pages.__getitem__) as fetch:
            rows = rss.collect_source(FEED)
        self.assertEqual([c.args[0] for c in fetch.call_args_list], [FEED, HOME])
        self.assertEqual([i['title'] for i in rows], ['Story', TITLE])
        self.assertEqual((rows[1]['url'], rows[1]['teaser']), (URL, 'Summary'))

    def test_failure_does_not_promote_rss_liveblog(self):
        status = {}
        with patch.object(rss, 'fetch', side_effect=[RSS, TimeoutError()]):
            rows = rss.collect_source(FEED, status)
        self.assertEqual([i['title'] for i in rows], ['Story'])
        self.assertIn('kunne ikke', status['bbc'])

    def test_replacement_and_removal_including_counts(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, RSS_DB_PATH=folder+'/rss.db'), \
                patch.object(rss, 'today', return_value='2026-12-14'), \
                patch('time.time', return_value=1797253200), \
                patch.dict(rss.SOURCES, international={SOURCE: FEED}):
            rss.initialize()
            for home, expected in [(OTHER, ['Other', 'Story']), (LEAD, [TITLE, 'Story']),
                                   (NORMAL, ['Story'])]:
                rss.claim_refresh('international')
                with patch.object(rss, 'fetch', side_effect=[RSS, home.encode()]):
                    rss.refresh('international')
                rows, counts, new, _ = rss.view('international', SOURCE)
                self.assertEqual([r['title'] for r in rows], expected)
                self.assertEqual(counts[SOURCE], len(expected))
                self.assertEqual(new[SOURCE], len(expected))
