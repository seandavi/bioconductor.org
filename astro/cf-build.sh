#!/usr/bin/env bash
# The build command of Cloudflare Workers Builds, run from the repository root.
set -euo pipefail
python3 -m venv /tmp/build
/tmp/build/bin/pip install -q pyyaml rust-just
export PATH="/tmp/build/bin:$PATH"
export SITE_PART=content  # the checks below read it too
just install
just build-content
just parity-content
# Cloudflare deploys without waiting for GitHub's checks, so what must not reach
# the site is checked here as well.
(cd astro && node check-canonical.mjs && node check-sitemap.mjs && node check-robots.mjs)
# When this build was made: pages such as the event lists depend on the day.
date -u '+%F %T UTC' > astro/dist/built.txt
