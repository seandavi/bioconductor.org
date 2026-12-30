import tempfile
import unittest
from pathlib import Path

from pipeline.assets import stage


class Stage(unittest.TestCase):
    def test_what_is_staged(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("assets/robots.txt", "assets/.htaccess", "assets/developers/rss-feeds/gitlog.xml",
                      "assets/js/a.js", "content/about/index.md", "content/about/x.pdf", "content/style/s.css",
                      "content/sitemap.xml", "astro/public/stale/old.txt"):
                p = Path(d, f)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(f)
            stage(d)
            public = Path(d, "astro/public")
            self.assertEqual(sorted(str(p.relative_to(public)) for p in public.rglob("*") if p.is_file()),
                             [".htaccess", "about/x.pdf", "js/a.js"])


if __name__ == "__main__":
    unittest.main()
