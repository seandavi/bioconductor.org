"""Stage the static files Astro publishes as they are.

    python3 -m pipeline.assets     # assets/ and content/'s downloads -> astro/public/

All of assets/, plus the downloadable files that sit beside pages in content/.
"""

import os
import shutil
from pathlib import Path

SOURCES = (".md", ".html", ".haml", ".yaml")


def wanted(root, rel):
    if root == "assets":
        # robots.txt is generated; the gitlog feeds went with /developers/gitlog/.
        gitlog = rel.parent == Path("developers/rss-feeds") and rel.match("gitlog*.xml")
        return rel != Path("robots.txt") and not gitlog
    return rel.suffix not in SOURCES and rel.parts[0] != "style" and rel != Path("sitemap.xml")


def files(src):
    def fail(err):  # os.walk and rglob skip a directory they can't read
        raise err
    for d, dirs, names in os.walk(src, onerror=fail):
        yield from (Path(d, n) for n in names + [x for x in dirs if Path(d, x).is_symlink()])


def stage(repo=".", dest="astro/public"):
    dest = Path(repo, dest)
    dest.mkdir(parents=True, exist_ok=True)
    for old in dest.iterdir():  # not dest itself, which may be a symlink
        shutil.rmtree(old) if old.is_dir() and not old.is_symlink() else old.unlink()
    for root in ("assets", "content"):
        src = Path(repo, root)
        for f in files(src):
            rel = f.relative_to(src)
            if wanted(root, rel):
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest / rel, follow_symlinks=False)


if __name__ == "__main__":
    stage()
