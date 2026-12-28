import json
import os
import tempfile
import unittest

from pipeline.registry import add_vignettes, adapt, blocked, reason, releases, status, write

CONFIG = ('release_version: "3.24"\ndevel_version: "3.25"\n'
          'r_ver_for_bioc_ver:\n  "3.9": "3.6"\n  "3.22": "4.5"\n  "3.23": "4.6"\n  "3.24": "4.6"\n  "3.25": "4.7"\n  "3.26": "4.7"\n')


def entry(published=None, gate=None, failure=None):
    return {"published": published, "gate": gate, "failure": failure}


def gate(version, **failed):
    return {"version": version, "propagate": not failed, "reasons": [{"rule": "version-parse", "ok": True}]
            + [{"rule": k.replace("_", "-"), "ok": False, "detail": v} for k, v in failed.items()]}


class Adapt(unittest.TestCase):
    def test_adds_the_root_term_and_sorts(self):
        out = adapt({"limma": {"Package": "limma", "biocViews": ["Microarray", "Bayesian", "Software"]},
                     "noViews": {"Package": "noViews"}}, "bioc")
        self.assertEqual(out["limma"], {"Package": "limma", "biocViews": ["Bayesian", "Microarray", "Software"]})
        self.assertEqual(out["noViews"]["biocViews"], ["Software"])


class Write(unittest.TestCase):
    def test_registry_releases_only_no_stale_data_no_empty_repos(self):
        repo = tempfile.mkdtemp()
        with open(os.path.join(repo, "config.yaml"), "w") as fh:
            fh.write(CONFIG)
        out = os.path.join(repo, "data")
        os.makedirs(os.path.join(out, "3.23", "bioc"))  # left by a snapshot run
        os.makedirs(os.path.join(out, "site"))
        fetch = lambda v, r: {} if r == "data/annotation" else {f"{r}-pkg": {"Package": "x", "Version": v}}
        tree = lambda v: [{"data": f"Software {v}", "attr": {"packageList": "x"}}]
        checks = lambda v, r: {"bioc-pkg": entry({"version": "1", "origin": "bioconductor"}), "late": entry(gate=gate("2.0", families="x"))} if r == "bioc" else {}
        write(repo, out, fetch, tree, checks, lambda v, r: {})
        self.assertEqual(sorted(os.listdir(out)), ["3.23", "3.24", "3.25", "site"])
        with open(os.path.join(out, "3.23", "tree.json")) as fh:  # not live, but its pages link to BiocViews.html
            self.assertEqual(json.load(fh), tree("3.23"))
        self.assertFalse(os.path.exists(os.path.join(out, "3.23", "bioc", "blocked.json")))
        with open(os.path.join(out, "3.24", "bioc", "blocked.json")) as fh:
            self.assertEqual(json.load(fh), {"late": {"Package": "late", "blocked": {"kind": "check", "version": "2.0"}}})
        self.assertFalse(os.path.exists(os.path.join(out, "3.25", "data", "annotation")))
        with open(os.path.join(out, "3.25", "workflows", "packages.json")) as fh:
            self.assertEqual(json.load(fh), {"workflows-pkg": {"Package": "x", "Version": "3.25", "biocViews": ["Workflow"]}})
        with open(os.path.join(out, "3.24", "books", "packages.json")) as fh:  # its own repository, not bioc
            self.assertEqual(json.load(fh)["books-pkg"]["biocViews"], ["Software"])
        with open(os.path.join(out, "3.25", "tree.json")) as fh:  # where the snapshot puts it
            self.assertEqual(json.load(fh), tree("3.25"))
        with open(os.path.join(out, "3.24", "provenance.json")) as fh:
            self.assertEqual(json.load(fh)["r_version"], "4.6")

    def test_a_failed_tree_fetch_fails_the_build(self):
        repo = tempfile.mkdtemp()
        with open(os.path.join(repo, "config.yaml"), "w") as fh:
            fh.write(CONFIG)

        def tree(v):
            raise OSError("HTTP Error 404")
        with self.assertRaises(OSError):
            write(repo, os.path.join(repo, "data"), lambda v, r: {"p": {"Package": "p"}}, tree, lambda v, r: {}, lambda v, r: {})


class Extras(unittest.TestCase):
    def test_vignettes_of_copies_only(self):
        docs = {"instDoc": ["a.Rmd", "a.html", "guide.pdf", "a.R", "fig/x.pdf", "data.csv"]}
        recs = {"copy": {"Version": "1"}, "built": {"Version": "1"}, "listed": {"Version": "1", "vignettes": ["v"]}, "newer": {"Version": "2"}}
        entry = {"origin": "bioconductor", "version": "1", "files": docs}
        add_vignettes(recs, {"copy": entry, "built": {**entry, "origin": "r-universe"}, "listed": entry, "newer": entry})
        p = "vignettes/copy/inst/doc/"
        self.assertEqual(recs, {"copy": {"Version": "1", "vignettes": [p + "a.html", p + "guide.pdf"], "Rfiles": [p + "a.R"]},
                                "built": {"Version": "1"}, "listed": {"Version": "1", "vignettes": ["v"]}, "newer": {"Version": "2"}})

    def test_status_counts_the_published_versions_gating_checks(self):
        job = lambda config, check, version="2", gating=True, commit="c": {
            "config": config, "check": check, "version": version, "gating": gating, "commit": commit}
        p = {"published": {"version": "2", "origin": "r-universe", "published_at": "T"}, "jobs": [
            job("source", "OK"), job("linux-release-x86_64", "NOTE"), job("windows-release-x86_64", "ERROR"),
            job("macos-release-arm64", None), job("linux-devel-x86_64", "ERROR", gating=False),
            job("linux-release-x86_64", "ERROR", commit="later")]}
        self.assertEqual(status(p, "2", "c"), {"published_at": "T", "passed": ["Linux"], "failed": ["Windows"]})
        self.assertEqual(status({**p, "jobs": [job("linux-release-x86_64", "ERROR", version="3")]}, "2", "c"),
                         {"published_at": "T", "passed": [], "failed": []})
        self.assertEqual(status({**p, "jobs": [job("source", "ERROR"), job("linux-release-x86_64", "OK")]}, "2", "c")["failed"], ["Linux"])
        self.assertIsNone(status(p, "2.1", "c"))  # published between the two fetches
        self.assertIsNone(status({**p, "published": {**p["published"], "origin": "bioconductor"}}, "2", "c"))
        self.assertIsNone(status({"published": None, "jobs": []}, "2", "c"))


class Blocked(unittest.TestCase):
    def test_releases_from_first_to_devel_in_numeric_order(self):
        path = os.path.join(tempfile.mkdtemp(), "config.yaml")
        with open(path, "w") as fh:
            fh.write(CONFIG)
        versions, live = releases(path)
        self.assertEqual(list(versions.items()), [("3.23", "4.6"), ("3.24", "4.6"), ("3.25", "4.7")])
        self.assertEqual(live, {"3.24", "3.25"})

    def test_reason(self):
        self.assertEqual(reason(entry(gate=gate("1.0", build_status="failure", families="none"))), {"kind": "build", "version": "1.0"})
        self.assertEqual(reason(entry(gate=gate("1.0", families="none"))), {"kind": "check", "version": "1.0"})
        self.assertEqual(reason(entry(gate=gate("1.0", deps="needs phyloseq, which is not in this repository"))),
                         {"kind": "deps", "needs": "phyloseq", "version": "1.0"})
        self.assertEqual(reason(entry(gate=gate("1.0", deps="needs b (>= 2.0), published 1.0")))["needs"], "b (>= 2.0)")
        self.assertEqual(reason(entry(failure={"version": "1.1"})), {"kind": "build", "version": "1.1"})
        self.assertEqual(reason(entry()), {"kind": "other", "version": None})  # built, not judged yet: no failure to report
        self.assertEqual(reason(entry(gate=gate("1.0", families="x"), failure={"version": "1.1"})),
                         {"kind": "check", "version": "1.0", "newer": {"version": "1.1"}})
        self.assertEqual(reason(entry(gate=gate("1.0", manifest="x"))), {"kind": "other", "version": "1.0"})

    def test_a_dependency_published_since_is_not_named(self):
        checks = {"bioc": {"a": entry(gate=gate("1", deps="needs b, which is not here")), "b": entry({"version": "1"})}}
        self.assertEqual(blocked(checks, {"bioc": {"b": {}}}, [])["bioc"]["a"]["blocked"], {"kind": "other", "version": "1"})

    def test_text_and_repository_come_from_the_newest_release_that_has_it(self):
        checks = {"bioc": {"wf": entry(gate=gate("3", families="x")), "new": entry(failure={"version": None}),
                           "ok": entry({"version": "1"}), "elsewhere": entry()}}
        earlier = [("3.24", {"bioc": {"other": {}}}),
                   ("3.23", {"workflows": {"wf": {"Title": "T", "Version": "2", "Imports": ["x"]}}})]
        out = blocked(checks, {"workflows": {"elsewhere": {}}}, earlier)
        self.assertEqual(out, {
            "workflows": {"wf": {"Package": "wf", "blocked": {"kind": "check", "version": "3"}, "Title": "T",
                                 "last": {"version": "3.23", "repo": "workflows", "Version": "2"}}},
            "bioc": {"new": {"Package": "new", "blocked": {"kind": "build", "version": None}}}})


if __name__ == "__main__":
    unittest.main()
