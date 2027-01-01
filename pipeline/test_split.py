import os
import shutil
import tempfile
import unittest
from unittest import mock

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
        touch(self.full, FRAGMENT, "search")
        shutil.copytree(self.full, self.packages)
        complete = mock.patch.object(split, "incomplete", return_value=[])
        complete.start()
        self.addCleanup(complete.stop)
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

    def test_a_live_version_without_its_pages_is_incomplete(self):
        mock.patch.stopall()
        config = os.path.join(self.full, "config.yaml")
        touch(self.full, "config.yaml", 'release_version: "3.24"\ndevel_version: "3.25"\n')
        touch(self.full, "packages/3.24/bioc/html/a.html", "a")
        with mock.patch.object(split, "MIN_SOFTWARE", 1):
            found = split.incomplete(self.full, config)
        self.assertEqual([f[:4] for f in found], ["3.25"])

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
        touch(self.packages, "help/extra.html")
        touch(self.full, "help/extra.html")
        self.assertEqual(split.problems(self.full, self.content, self.packages), [
            "content build differs from the full build: /index.html",
            "content build differs from the full build: /next.html",
            "in both builds: /next.html",
            "in neither build: /help/faq/index.html",
            "in neither build: /%s" % FRAGMENT,
            "missing from the package build: /%s" % FRAGMENT,
            "missing from the package build: /robots.txt",
            "not in the full build: /_astro/client.linked.js",
            "packages build differs from the full build: /config.yaml",
            "the content build's, in the package build: /help/extra.html",
        ])
