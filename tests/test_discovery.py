import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_discovery as discovery
from language_registry import LANGUAGES, english_name

ROOT=Path(__file__).resolve().parents[1]
PUBLIC=ROOT/"public"
BASE="https://experimentalnewsroom.org/"

class DiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.articles=json.loads((PUBLIC/"content"/"articles.json").read_text(encoding="utf-8"))

    def test_article_author_override_preserves_default(self):
        article = dict(self.articles[0])
        article.pop("author_name", None)
        def metadata(item):
            block = discovery.article_block(item, '<html lang="nb">')
            return json.loads(block.split('<script type="application/ld+json">\n')[1].split('\n</script>')[0])
        self.assertEqual(metadata(article)["author"]["name"], "Bjørn Moe Aldema")
        article["author_name"] = "Moe Aldemas"
        self.assertEqual(metadata(article)["author"]["name"], "Moe Aldemas")
        self.assertEqual(metadata(article)["headline"], article["title"])

    def test_sitemap_and_feed_parse(self):
        ET.parse(PUBLIC/"sitemap.xml"); ET.parse(PUBLIC/"feed.xml")

    def test_every_article_is_discoverable(self):
        sitemap=(PUBLIC/"sitemap.xml").read_text(encoding="utf-8")
        feed=(PUBLIC/"feed.xml").read_text(encoding="utf-8")
        for a in self.articles:
            url=BASE+urlsplit(a["url"]).path
            self.assertIn(url,sitemap)
            self.assertIn(url,feed)

    def test_every_article_has_structured_metadata_after_build(self):
        for a in self.articles:
            path=PUBLIC/urlsplit(a["url"]).path
            text=path.read_text(encoding="utf-8")
            self.assertIn('rel="canonical"',text,path)
            self.assertIn('"@type":"NewsArticle"',text,path)
            self.assertIn('type="application/rss+xml"',text,path)

    def test_ai_search_and_crawler_surfaces(self):
        robots=(PUBLIC/"robots.txt").read_text(encoding="utf-8")
        self.assertIn("OAI-SearchBot",robots)
        self.assertIn("ChatGPT-User",robots)
        self.assertIn("Sitemap: https://experimentalnewsroom.org/sitemap.xml",robots)
        self.assertTrue((PUBLIC/"llms.txt").exists())

    def test_language_and_series_urls(self):
        sitemap=(PUBLIC/"sitemap.xml").read_text(encoding="utf-8")
        for rel in ["nb/","en/","series/institusjon/","series/institusjon/nb/","series/institusjon/en/"]:
            self.assertIn(BASE+rel,sitemap)
        nb=(PUBLIC/"series"/"institusjon"/"nb"/"index.html").read_text(encoding="utf-8")
        en=(PUBLIC/"series"/"institusjon"/"en"/"index.html").read_text(encoding="utf-8")
        self.assertIn('hreflang="en"',nb)
        self.assertIn('hreflang="nb"',en)

    def test_language_entrances_follow_real_registered_pages(self):
        entrances=discovery.published_language_entrances(PUBLIC)
        sitemap=(PUBLIC/"sitemap.xml").read_text(encoding="utf-8")
        llms=(PUBLIC/"llms.txt").read_text(encoding="utf-8")
        self.assertIn(("nb","nb/"),entrances)
        self.assertIn(("en","en/"),entrances)
        self.assertNotIn("\\n",llms)
        for code,path in entrances:
            self.assertIn(code,LANGUAGES)
            self.assertTrue((PUBLIC/path/"index.html").is_file())
            self.assertIn(BASE+path,sitemap)
            self.assertIn(english_name(code)+" entrance: "+BASE+path,llms)
        for code in LANGUAGES:
            candidate=PUBLIC/code/"index.html"
            if candidate.is_file():
                continue
            self.assertNotIn(english_name(code)+" entrance: "+BASE+code+"/",llms)

    def test_sitemap_does_not_invent_language_entrance_dates(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as temporary:
            public = Path(temporary)
            for code in ("nb", "en"):
                (public / code).mkdir()
                (public / code / "index.html").write_text(f'<html lang="{code}"></html>', encoding="utf-8")
            with patch.object(discovery, "PUBLIC", public), \
                    patch.object(discovery, "build_reader_support"), \
                    patch.object(discovery, "build_reader_navigation"):
                discovery.build([])
            entries = ET.parse(public / "sitemap.xml").findall("{*}url")
            for code in ("nb", "en"):
                matches = [e for e in entries if e.findtext("{*}loc") == BASE + code + "/"]
                self.assertEqual(len(matches), 1)
                self.assertIsNone(matches[0].find("{*}lastmod"))

    def test_language_entrance_requires_actual_html_lang(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temporary:
            public = Path(temporary)
            for code, document in {
                "nb": '<HTML data-lang="hi" LANG = "nb"></HTML>',
                "hi": '<html data-lang="hi"></html>',
            }.items():
                (public / code).mkdir()
                (public / code / "index.html").write_text(document, encoding="utf-8")
            entrances = discovery.published_language_entrances(public)
            self.assertIn(("nb", "nb/"), entrances)
            self.assertNotIn(("hi", "hi/"), entrances)

    def test_language_entrance_ignores_quoted_attribute_text(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temporary:
            public = Path(temporary)
            cases = {
                "nb": '<!-- <html lang="nb"> --><html data-note=\' lang="nb"\'></html>',
                "en": '<HTML LANG = "en" data-note=\' lang="nb"\'></HTML>',
                "hi": '<html data-note=\' lang="hi"\'></html>',
            }
            for code, document in cases.items():
                (public / code).mkdir()
                (public / code / "index.html").write_text(document, encoding="utf-8")
            entrances = discovery.published_language_entrances(public)
            self.assertNotIn(("nb", "nb/"), entrances)
            self.assertIn(("en", "en/"), entrances)
            self.assertNotIn(("hi", "hi/"), entrances)

    def test_norway_view(self):
        text=(PUBLIC/"norway"/"index.html").read_text(encoding="utf-8")
        self.assertIn("<h2>Norge</h2>",text)
        self.assertIn("Norway",text)

if __name__=="__main__": unittest.main()
