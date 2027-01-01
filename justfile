# Build the site with Astro (astro/) from this repo's content/.
#
# Inputs are staged under astro/ (gitignored): `data` unpacks the package-data
# snapshot the platform publishes, then `content` and `assets` overwrite its
# prose and asset copies with this checkout's own.

# List the recipes.
default:
    @just --list

# Package-data snapshot (releases, packages, biocViews tree) -> astro/data/.
# The tarball is kept: CI's build id includes its hash. SITE_DATA=registry takes
# package data and biocViews trees, 3.23 to devel, from registry-next instead
# (pipeline/registry.py). Also the large-files
# list /developers/help_wanted/ shows. That list lives in a personal repo, so a
# failed fetch only warns: the page links to it instead. It isn't in the build
# id, so a changed list shows up with the next code or snapshot change.
data:
    mkdir -p astro
    if [ "${SITE_DATA:-snapshot}" = registry ]; then python3 -m pipeline.registry astro/data; \
    elif [ "${SITE_DATA:-snapshot}" = snapshot ]; then rm -rf astro/data/[0-9]*; curl -fsSL https://bioconductor.org/_ci/site-data.tar.zst | tee astro/site-data.tar.zst | zstd -dc | tar -x -C astro; \
    else echo "SITE_DATA must be snapshot or registry, not $SITE_DATA" >&2; exit 1; fi
    curl -fsSL --max-time 60 -o astro/data/large-files.csv https://raw.githubusercontent.com/lshep/LargeFileInvestigation/main/run2_Jan_2026/PackageMaintainers_LargeFiles_ForWebsite.csv || { rm -f astro/data/large-files.csv; echo '::warning::large-files CSV fetch failed; /developers/help_wanted/ links to it instead'; }

# Prose pages, events and config -> astro/data/site/; courses -> astro/data/courses/.
content:
    python3 -c 'from pipeline import content, courses; content.write(".", "astro/data"); courses.write(".", "astro/data")'

# Static files -> astro/public/: all of assets/, plus the downloadable files that
# sit beside pages in content/. robots.txt is generated (src/pages/robots.txt.js),
# and the gitlog feeds went with /developers/gitlog/.
assets:
    python3 -m pipeline.assets

# Install Astro's dependencies.
install:
    cd astro && npm ci

# Dev server.
dev: data content assets
    cd astro && npm run dev

# Full static build -> astro/dist/.
build: data content assets
    cd astro && npm run build

# The content pages alone, with no package data -> astro/dist/ (src/lib/part.js).
build-content: content assets
    rm -f astro/public/packages/.htaccess  # Apache's, on an address the package build owns
    cd astro && npm run build:content
    cp astro/content-redirects astro/dist/_redirects

# The package pages, search, /next/ and what changes with them -> astro/dist/: a
# full build, indexed, with the rest then removed (pipeline/split.py).
build-packages: data content assets
    cd astro && SITE_PART=packages npm run build
    python3 -m pipeline.split prune astro/dist

# Is everything nanoc would publish from this repo in the build? (run after build)
parity:
    python3 -m pipeline.parity astro/dist

# The same for `just build-content`, which must also hold nothing of the package build's.
parity-content:
    SITE_PART=content python3 -m pipeline.parity astro/dist

# Do the content and package builds add up to the full one? Makes all three, in split/.
parity-packages:
    rm -rf split && mkdir split
    SITE_PART= just build && mv astro/dist split/full
    just build-content && mv astro/dist split/content
    just build-packages && mv astro/dist split/packages
    python3 -m pipeline.split check split/full split/content split/packages

# Importer and renderer tests.
test:
    python3 -m unittest discover -s pipeline -p 'test_*.py' -t .
    cd astro && node --test src/lib/*.test.mjs
