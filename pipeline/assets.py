"""Stage the static files Astro publishes as they are.

    python3 -m pipeline.assets     # assets/ and content/'s downloads -> astro/public/

All of assets/, plus the downloadable files that sit beside pages in content/.
"""

import shutil
from pathlib import Path

SOURCES = (".md", ".html", ".haml", ".yaml")


def wanted(root, rel):
    if root == "assets":
        # robots.txt is generated; the gitlog feeds went with /developers/gitlog/.
        return rel != Path("robots.txt") and not rel.match("developers/rss-feeds/gitlog*.xml")
    return rel.suffix not in SOURCES and rel.parts[0] != "style" and rel != Path("sitemap.xml")


def stage(repo=".", dest="astro/public"):
    dest = Path(repo, dest)
    dest.mkdir(parents=True, exist_ok=True)
    for old in dest.iterdir():  # not dest itself, which may be a symlink
        shutil.rmtree(old) if old.is_dir() and not old.is_symlink() else old.unlink()
    for root in ("assets", "content"):
        src = Path(repo, root)
        for f in src.rglob("*"):
            rel = f.relative_to(src)
            if (f.is_symlink() or f.is_file()) and wanted(root, rel):
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest / rel, follow_symlinks=False)


if __name__ == "__main__":
    stage()
