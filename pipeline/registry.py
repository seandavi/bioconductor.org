"""Package data from registry-next instead of the site-data snapshot (`SITE_DATA=registry just data`).

For every release the registry holds, 3.23 (FIRST) to devel, each repository's
packages.json comes from registry-next's metadata route (ADR 0015) and is written where the
snapshot would put it, astro/data/<version>/<repo>/packages.json, so the renderer is unchanged.
This is the one place the registry's shape is adapted to the snapshot's
(seandavi/bioc-infrastructure#252, ADR 0016:
https://seandavi.github.io/bioc-infrastructure/adr/0016-the-standalone-site-is-the-astro-branch-fed-by-the-registry.html).

Missing stays missing: nothing is taken from the snapshot, a repository the registry has no
packages for is not written (no index page), and fields it lacks (since, releases, hasArchive,
Archs, ...) are left out, so the page drops what reads them. Each version's tree.json (the
BiocViews pages) comes from the same route, already in the snapshot's shape, and a failed fetch
fails the build, but for a release that is no longer live: the registry has no tree for 3.23.

Two things the metadata route lacks are added. `vignettes`, for packages copied from
bioconductor.org: their files are in the registry, but the builder's list is not (3.23 is all
copies). `registry`, for the live releases: when the package was published and where its checks
passed, for the line under its name.

A package the registry has seen but not published in a live release goes in blocked.json beside
packages.json, with why, and its text from the newest earlier release that has it. It is a file of
its own so that indexes, search, the sitemap and BiocViews keep listing only what can be installed
(seandavi/bioc-infrastructure#399). Books are the registry's own `books` repository and render under
/packages/<version>/books/ (bioconductor.org lists them under bioc).
"""

import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request

import yaml

REGISTRY = os.environ.get("REGISTRY_URL", "https://bioc-registry-next.seandavi.workers.dev")
FIRST = "3.23"  # Older releases are the archive, not the registry's (ADR 0017).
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
    req = urllib.request.Request(f"{REGISTRY}/{path}", headers={"User-Agent": "bioconductor.org-site-build"})
    with urllib.request.urlopen(req, timeout=120) as r:  # a non-200 raises: no silent empty repo or tree
        return json.load(r)


def fetch(version, repo):
    return get(f"api/v1/metadata/{version}/packages.json?repo={repo}")


def fetch_tree(version):
    return get(f"api/v1/metadata/{version}/tree.json")


def fetch_checks(version, repo):
    try:
        return get(f"packages/{version}/{repo}/checks.json")["packages"]
    except urllib.error.HTTPError as e:
        if e.code == 404:  # the registry has built nothing for this repository
            return {}
        raise


def fetch_index(version, repo):
    try:
        return get(f"packages/{version}/{repo}/index.json")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        raise


def add_vignettes(records, index):
    """List the vignettes of copies from bioconductor.org: every HTML and PDF file in inst/doc.

    That is what bioconductor.org's VIEWS lists too: the same for 3,764 of 3.23's 3,767 packages
    (2026-12-23). Their titles are not known, so the page shows file names."""
    for name, rec in records.items():
        entry = index.get(name)
        if "vignettes" in rec or not entry or entry["origin"] != "bioconductor" or entry["version"] != rec["Version"]:
            continue
        docs = entry["files"].get("instDoc", [])
        files = [f for f in docs if re.fullmatch(r"[^/]+\.(html|pdf)", f)]
        if files:
            rec["vignettes"] = [f"vignettes/{name}/inst/doc/{f}" for f in files]
        scripts = [f for f in docs if re.fullmatch(r"[^/]+\.R", f)]
        if scripts:
            rec.setdefault("Rfiles", [f"vignettes/{name}/inst/doc/{f}" for f in scripts])


PLATFORMS = {"linux": "Linux", "windows": "Windows", "macos": "macOS"}


def status(p, version, commit):
    """What a published package's page says under its name: {published_at, passed, failed}, or None.

    version, commit: what the page shows, from the metadata and the index. The files are fetched one
    after the other, so a package can be published in between: then there is nothing to say. Only checks
    of that very build count, not of a later commit with the same version. Copies from bioconductor.org
    were not built here, and their date is the day of the copy."""
    pub = p["published"]
    if not pub or pub["origin"] == "bioconductor" or pub["version"] != version:
        return None
    verdicts = {}
    for j in p["jobs"] if not p.get("pushed") else []:
        if not (j["gating"] and j["check"] and j["version"] == version and j["commit"] == commit):
            continue
        name, ok = PLATFORMS.get(j["config"].split("-")[0]), j["check"] in ("OK", "NOTE", "WARNING")
        if name:
            verdicts.setdefault(name, []).append(ok)
        elif j["config"] == "source" and not ok:  # the build itself, on Linux: only its failure says anything
            verdicts.setdefault("Linux", []).append(False)
    return {"published_at": pub["published_at"],
            "passed": [n for n in PLATFORMS.values() if n in verdicts and all(verdicts[n])],
            "failed": [n for n in PLATFORMS.values() if n in verdicts and not all(verdicts[n])]}


def key(version):
    return tuple(int(n) for n in version.split("."))


def releases(config):
    """({bioc version: R major.minor} from FIRST to devel, oldest first; the live two) from config.yaml."""
    with open(config, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    live = {str(cfg["release_version"]), str(cfg["devel_version"])}
    r = {str(v): str(m) for v, m in cfg["r_ver_for_bioc_ver"].items()}
    return {v: r[v] for v in sorted({*r, *live}, key=key) if key(FIRST) <= key(v) <= max(map(key, live))}, live


def reason(p):
    """Why a checks.json entry is not published, as {kind, version, needs?, newer?} for the page to word.

    newer: a later commit whose build failed, while the gate's decision is on an earlier build."""
    gate, failure = p["gate"], p["failure"]
    if not gate:  # never judged: say it failed only if a build is known to have
        return {"kind": "build" if failure else "other", "version": failure["version"] if failure else None}
    failed = {r["rule"]: r.get("detail", "") for r in gate["reasons"] if not r["ok"]}
    if "build-status" in failed:
        kind = {"kind": "build"}
    elif "families" in failed or "source-check" in failed:
        kind = {"kind": "check"}
    elif m := re.match(r"needs ([A-Za-z][A-Za-z0-9.]*(?: \([^)]*\))?)", failed.get("deps", "")):
        kind = {"kind": "deps", "needs": m[1]}
    else:
        kind = {"kind": "other"}
    return {**kind, "version": gate["version"], **({"newer": {"version": failure["version"]}} if failure else {})}


# What a blocked package's page shows of the last release that has it.
TEXT = ["Title", "Description", "Author", "Maintainer", "URL", "BugReports"]


def blocked(checks, published, earlier):
    """{repo: {package: record}} of a release's unpublished packages.

    checks: {repo: checks.json's packages}. published: {repo: names}, that release's.
    earlier: [(version, {repo: records})], newest first.
    """
    names = set().union(*published.values())
    out = {}
    for repo, packages in checks.items():
        for name, p in packages.items():
            if p["published"] or name in names:
                continue
            why = reason(p)
            if why.get("needs") in names:  # published since the gate decided; it decides again on the next build
                del why["needs"]
                why["kind"] = "other"
            rec = {"Package": name, "blocked": why}
            last = next(((v, r, recs[name]) for v, repos in earlier for r, recs in repos.items() if name in recs), None)
            if last:
                version, repo_then, was = last
                rec |= {k: was[k] for k in TEXT if k in was}
                rec["last"] = {"version": version, "repo": repo_then, "Version": was["Version"]}
            # Where the last release had it: the registry can file a package it never published elsewhere.
            out.setdefault(last[1] if last else repo, {})[name] = rec
    return out


def write(repo_dir, outdir, fetch=fetch, fetch_tree=fetch_tree, fetch_checks=fetch_checks, fetch_index=fetch_index):
    os.makedirs(outdir, exist_ok=True)
    # Package data left by an earlier snapshot run would render beside the registry's.
    for d in os.listdir(outdir):
        if re.fullmatch(r"\d+\.\d+", d):
            shutil.rmtree(os.path.join(outdir, d))
    versions, live = releases(os.path.join(repo_dir, "config.yaml"))
    earlier = []  # newest first
    for version, r_version in versions.items():
        counts, had = {}, {}
        checks = {repo: fetch_checks(version, repo) for repo in REPOS} if version in live else {}
        entries = {name: p for packages in checks.values() for name, p in packages.items()}
        for repo in REPOS:
            records = fetch(version, repo)
            counts[repo] = len(records)
            had[repo] = records
            if not records:
                print(f"::warning::registry-next has no {version}/{repo} packages; no pages for it", file=sys.stderr)
                continue
            index = fetch_index(version, repo)
            add_vignettes(records, index)
            for name, rec in records.items():
                said = name in entries and name in index and status(entries[name], rec["Version"], index[name]["git_commit"])
                if said:
                    rec["registry"] = said
            path = os.path.join(outdir, version, repo, "packages.json")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(adapt(records, repo), fh, ensure_ascii=False)
        if version in live:
            with open(os.path.join(outdir, version, "tree.json"), "w", encoding="utf-8") as fh:
                json.dump(fetch_tree(version), fh, ensure_ascii=False)
            waiting = blocked(checks, had, earlier)
            for repo, records in waiting.items():
                path = os.path.join(outdir, version, repo, "blocked.json")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(records, fh, ensure_ascii=False)
            counts["blocked"] = sum(map(len, waiting.values()))
        earlier.insert(0, (version, had))
        # rVersion() reads r_version here; config.yaml is where the registry learns it too.
        with open(os.path.join(outdir, version, "provenance.json"), "w", encoding="utf-8") as fh:
            json.dump({"bioc_version": version, "r_version": r_version, "r_version_from": "config.yaml",
                       "origin": f"{REGISTRY}/api/v1/metadata/{version}/packages.json", "packages": counts},
                      fh, indent=1)
        print(f"[registry] {version}: " + ", ".join(f"{k} {n}" for k, n in counts.items()), file=sys.stderr)


if __name__ == "__main__":
    write(".", sys.argv[1] if len(sys.argv) > 1 else "astro/data")
