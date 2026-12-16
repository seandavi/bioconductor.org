"""Package data from registry-next instead of the site-data snapshot (`SITE_DATA=registry just data`).

For the live releases only (config.yaml's release_version and devel_version), each repository's
packages.json comes from registry-next's metadata route (ADR 0015) and is written where the
snapshot would put it, astro/data/<version>/<repo>/packages.json, so the renderer is unchanged.
This is the one place the registry's shape is adapted to the snapshot's
(seandavi/bioc-infrastructure#252, ADR 0016:
https://seandavi.github.io/bioc-infrastructure/adr/0016-the-standalone-site-is-the-astro-branch-fed-by-the-registry.html).

Missing stays missing: nothing is taken from the snapshot, a repository the registry has no
packages for is not written (no index page), and fields it lacks (since, releases, hasArchive,
Archs, ...) are left out, so the page drops what reads them. Each version's tree.json (the
BiocViews pages) comes from the same route, already in the snapshot's shape, and a failed fetch
fails the build. Books are the registry's own `books` repository and render under
/packages/<version>/books/ (bioconductor.org lists them under bioc).
"""

import json
import os
import re
import shutil
import sys
import urllib.request

import yaml

REGISTRY = os.environ.get("REGISTRY_URL", "https://bioc-registry-next.seandavi.workers.dev")
REPOS = ["bioc", "data/annotation", "data/experiment", "workflows", "books"]

# The snapshot's pipeline adds the repository's root biocViews term to every package and sorts
# the list; packages don't declare it, so the registry's DESCRIPTION-as-written list lacks it.
# Books get Software, as on bioconductor.org, which lists them under bioc.
ROOT_TERM = {
    "bioc": "Software",
    "data/annotation": "AnnotationData",
    "data/experiment": "ExperimentData",
    "workflows": "Workflow",
    "books": "Software",
}


def adapt(records, repo):
    """The registry's packages.json for `repo` -> the snapshot's shape."""
    return {name: {**rec, "biocViews": sorted(set(rec.get("biocViews", [])) | {ROOT_TERM[repo]})}
            for name, rec in records.items()}


def get(path):
    req = urllib.request.Request(f"{REGISTRY}/api/v1/metadata/{path}", headers={"User-Agent": "bioconductor.org-site-build"})
    with urllib.request.urlopen(req, timeout=120) as r:  # a non-200 raises: no silent empty repo or tree
        return json.load(r)


def fetch(version, repo):
    return get(f"{version}/packages.json?repo={repo}")


def fetch_tree(version):
    return get(f"{version}/tree.json")


def live(config):
    """{bioc version: R major.minor} for config.yaml's release and devel."""
    with open(config, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    r = lambda v: ".".join(str(v).split(".")[:2])
    return {str(cfg["release_version"]): r(cfg["r_version_associated_with_release"]),
            str(cfg["devel_version"]): r(cfg["r_version_associated_with_devel"])}


def write(repo_dir, outdir, fetch=fetch, fetch_tree=fetch_tree):
    os.makedirs(outdir, exist_ok=True)
    # Package data left by an earlier snapshot run would render beside the registry's.
    for d in os.listdir(outdir):
        if re.fullmatch(r"\d+\.\d+", d):
            shutil.rmtree(os.path.join(outdir, d))
    for version, r_version in live(os.path.join(repo_dir, "config.yaml")).items():
        counts = {}
        for repo in REPOS:
            records = fetch(version, repo)
            counts[repo] = len(records)
            if not records:
                print(f"::warning::registry-next has no {version}/{repo} packages; no pages for it", file=sys.stderr)
                continue
            path = os.path.join(outdir, version, repo, "packages.json")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(adapt(records, repo), fh, ensure_ascii=False)
        with open(os.path.join(outdir, version, "tree.json"), "w", encoding="utf-8") as fh:
            json.dump(fetch_tree(version), fh, ensure_ascii=False)
        # rVersion() reads r_version here; config.yaml is where the registry learns it too.
        with open(os.path.join(outdir, version, "provenance.json"), "w", encoding="utf-8") as fh:
            json.dump({"bioc_version": version, "r_version": r_version, "r_version_from": "config.yaml",
                       "origin": f"{REGISTRY}/api/v1/metadata/{version}/packages.json", "packages": counts},
                      fh, indent=1)
        print(f"[registry] {version}: " + ", ".join(f"{k} {n}" for k, n in counts.items()), file=sys.stderr)


if __name__ == "__main__":
    write(".", sys.argv[1] if len(sys.argv) > 1 else "astro/data")
