"""The site as two builds (seandavi/bioc-infrastructure#478).

    python3 -m pipeline.split prune DIST                    # a full build -> the package build
    python3 -m pipeline.split check FULL CONTENT PACKAGES   # do the two add up to the full build?

The package build is a full build with everything it doesn't own removed, after
Pagefind has indexed it. Search covers the content pages and the sitemap lists
them, so both need those pages rendered, which takes seconds of the build.
"""

import gzip
import json
import os
import re
import sys

from pipeline.parity import PACKAGE_BUILD

# The only paths both builds may hold, and why.
SHARED = {
    r"/_astro/.*": "content-hashed names that pages of both builds link",
    r"/(config\.yaml|js/versions\.js|bioc-version|bioc-devel-version)":
        "made from config.yaml by both; serve the package build's, which change with its pages",
    r"/robots\.txt": "the same from both",
    r"/sitemap[\w-]*\.xml": "serve the package build's; the content build's list its own pages only",
}
# Not equal to the full build's by design: only in the content build.
CONTENT_DIFFERS = re.compile(r"^/sitemap[\w-]*\.xml$")
# Differ between any two builds: live registry data, live mirror probes, and
# Pagefind's hashes.
VOLATILE = re.compile(r"^/next(/|\.html$)|^/BioC_mirrors\.csv$|^/pagefind/pagefind-entry\.json$")
HASHED_NAME = re.compile(r"^/pagefind/.*\.pf_\w+$")
# Cloudflare's limits for a Worker's static assets.
MAX_FILES, MAX_BYTES = 100_000, 25 * 1024 * 1024


def shared(path):
    return any(re.fullmatch(pattern, path) for pattern in SHARED)


def owned(path):
    """Does the package build publish this path of the full build?"""
    return bool(PACKAGE_BUILD.match(path)) or shared(path)


def files(dist):
    """Site-absolute path -> file on disk."""
    return {"/" + os.path.relpath(os.path.join(d, fn), dist).replace(os.sep, "/"): os.path.join(d, fn)
            for d, _, fns in os.walk(dist) for fn in fns}


def prune(dist):
    # Pruning first would leave the content pages out of the search index.
    if not os.path.isfile(os.path.join(dist, "pagefind", "pagefind.js")):
        sys.exit("[split] %s is not an indexed build; not pruning it" % dist)
    for path, file in files(dist).items():
        if not owned(path):
            os.remove(file)
    for d, _, _ in os.walk(dist, topdown=False):
        if d != dist and not os.listdir(d):
            os.rmdir(d)


def content_extra(path, tree):
    """May the content build hold this path, which the full build lacks?"""
    if path == "/_redirects":  # its previews' links to package pages (justfile)
        return True
    # Astro emits React's runtime even where no page hydrates, under a name that
    # depends on what else was built. Harmless as long as nothing links it.
    name = os.path.basename(path).encode()
    return path.startswith("/_astro/") and not any(
        name in read(file, p) for p, file in tree.items() if p != path and p.endswith((".html", ".js")))


def read(file, path):
    with open(file, "rb") as fh:
        data = fh.read()
    if path.endswith("/BiocViews.html"):
        data = re.sub(rb'<astro-island uid="\w+"', b"<astro-island", data)  # random per build
    return data


def indexed(dist):
    """What Pagefind indexed: one record (url, text, filters) per page."""
    records = []
    for path, file in files(dist).items():
        if path.startswith("/pagefind/fragment/"):
            with open(file, "rb") as fh:
                data = gzip.decompress(fh.read())
            records.append(json.loads(data[data.index(b"{"):]))
    return sorted(records, key=lambda r: r["url"])


def problems(full, content, packages):
    trees = {"full": files(full), "content": files(content), "packages": files(packages)}
    paths = {k: {p for p in v if not HASHED_NAME.match(p)} for k, v in trees.items()}
    either = paths["content"] | paths["packages"]
    out = ["in neither build: " + p for p in paths["full"] - either]
    out += ["not in the full build: " + p for p in either - paths["full"]
            if p in paths["packages"] or not content_extra(p, trees["content"])]
    out += ["in both builds: " + p for p in paths["content"] & paths["packages"] if not shared(p)]
    # Coverage alone would accept these coming from the content build.
    out += ["missing from the package build: " + p for p in paths["full"] - paths["packages"] if owned(p)]
    for part in ("content", "packages"):
        for p in paths[part] & paths["full"]:
            if VOLATILE.match(p) or (part == "content" and CONTENT_DIFFERS.match(p)):
                continue
            if read(trees[part][p], p) != read(trees["full"][p], p):
                out.append("%s build differs from the full build: %s" % (part, p))
        if len(trees[part]) > MAX_FILES:
            out.append("%s build has %d files, over %d" % (part, len(trees[part]), MAX_FILES))
        out += ["%s build: over 25 MiB: %s" % (part, p)
                for p, f in trees[part].items() if os.path.getsize(f) > MAX_BYTES]
    if indexed(packages) != indexed(full):
        out.append("search: the package build's index does not hold the same pages as the full build's")
    return sorted(out)


def check(full, content, packages):
    found = problems(full, content, packages)
    for name, dist in (("full", full), ("content", content), ("packages", packages)):
        sizes = {p: os.path.getsize(f) for p, f in files(dist).items()}
        largest = max(sizes, key=sizes.get)
        print("[split] %s: %d files, largest %.1f MiB %s"
              % (name, len(sizes), sizes[largest] / 2**20, largest), file=sys.stderr)
    urls = [r["url"] for r in indexed(packages)]
    print("[split] search: %d pages indexed, %d of them not under /packages/"
          % (len(urls), sum(not u.startswith("/packages/") for u in urls)), file=sys.stderr)
    print("[split] in both builds: %d paths"
          % len(files(content).keys() & files(packages).keys()), file=sys.stderr)
    for pattern, reason in SHARED.items():
        print("  %s  (%s)" % (pattern, reason), file=sys.stderr)
    for p in found[:50]:
        print("  " + p, file=sys.stderr)
    print("[split] %d problems" % len(found), file=sys.stderr)
    return 1 if found else 0


def main(argv=None):
    command, *dirs = argv or sys.argv[1:]
    if command == "prune" and len(dirs) == 1:
        return prune(dirs[0])
    if command == "check" and len(dirs) == 3:
        return check(*dirs)
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
