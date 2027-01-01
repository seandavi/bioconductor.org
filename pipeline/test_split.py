import gzip
import os
import shutil
import tempfile
import unittest

from pipeline import split
from pipeline.test_parity import touch

FRAGMENT = "pagefind/fragment/en_1.pf_fragment"
OWNED = ["packages/3.24/BiocViews.html", "next.html", "help/search/index.html", "developers/help_wanted/index.html",
         "pagefind/pagefind.js", "_astro/x.js", "config.yaml", "js/versions.js", "robots.txt", "sitemap.xml",
         "sitemap-release-1.xml"]
CONTENT = ["index.html", "developers/index.html", "js/jquery.js", "help/faq/index.html"]


def names(dist):
    return sorted(p[1:] for p in split.files(dist))


class Split(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.full, self.content, self.packages = (os.path.join(tmp.name, d) for d in ("full", "content", "packages"))
        for rel in OWNED + CONTENT:
            touch(self.full, rel, rel)
        os.makedirs(os.path.join(self.full, "pagefind/fragment"))
        with open(os.path.join(self.full, FRAGMENT), "wb") as fh:
            fh.write(gzip.compress(b'pagefind_dcd{"url":"/help/faq/"}'))
        shutil.copytree(self.full, self.packages)
        split.prune(self.packages)
        for rel in CONTENT + ["_astro/x.js", "config.yaml", "robots.txt"]:
            touch(self.content, rel, rel)
        touch(self.content, "sitemap.xml", "content pages only")
        touch(self.content, "_redirects")
        touch(self.content, "_astro/client.unlinked.js")

    def test_prune_keeps_what_the_package_build_owns(self):
        self.assertEqual(names(self.packages), sorted(OWNED + [FRAGMENT]))
        self.assertFalse(os.path.exists(os.path.join(self.packages, "js/jquery.js")))

    def test_prune_refuses_an_unindexed_build(self):
        os.remove(os.path.join(self.full, "pagefind/pagefind.js"))
        with self.assertRaises(SystemExit):
            split.prune(self.full)
        self.assertIn("index.html", names(self.full))

    def test_builds_that_add_up(self):
        touch(self.packages, "packages/3.24/BiocViews.html", '<astro-island uid="Ab1" x>')
        touch(self.full, "packages/3.24/BiocViews.html", '<astro-island uid="Zz9" x>')
        self.assertEqual(split.problems(self.full, self.content, self.packages), [])

    def test_builds_that_do_not(self):
        os.remove(os.path.join(self.content, "help/faq/index.html"))
        os.remove(os.path.join(self.packages, "robots.txt"))  # the content build still covers it
        touch(self.content, "next.html")
        touch(self.content, "index.html", '<script src="/_astro/client.linked.js">')
        touch(self.content, "_astro/client.linked.js")
        touch(self.packages, "config.yaml", "stale")
        os.remove(os.path.join(self.packages, FRAGMENT))
        self.assertEqual(split.problems(self.full, self.content, self.packages), [
            "content build differs from the full build: /index.html",
            "in both builds: /next.html",
            "in neither build: /help/faq/index.html",
            "missing from the package build: /robots.txt",
            "not in the full build: /_astro/client.linked.js",
            "packages build differs from the full build: /config.yaml",
            "search: the package build's index does not hold the same pages as the full build's",
        ])
