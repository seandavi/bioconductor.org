#!/usr/bin/env bash
# The build command of Cloudflare Workers Builds, run from the repository root.
set -euo pipefail
case "${PACKAGES_WORKER:-}" in
  '' | bioc-packages | bioc-packages-dev) ;;
  *) echo "PACKAGES_WORKER must be bioc-packages or bioc-packages-dev, not $PACKAGES_WORKER" >&2; exit 1 ;;
esac
python3 -m venv /tmp/build
/tmp/build/bin/pip install -q pyyaml rust-just
export PATH="/tmp/build/bin:$PATH"
just install
if [ -n "${PACKAGES_WORKER:-}" ]; then
  just build-packages
else
  export SITE_PART=content  # the checks below read it too
  just build-content
  just parity-content
fi
# Cloudflare deploys without waiting for GitHub's checks, so what must not reach
# the site is checked here as well. Registry data's known gaps
# (seandavi/bioc-infrastructure#493) would fail them.
if [ "${SITE_DATA:-snapshot}" != registry ]; then
  (cd astro && node check-canonical.mjs && node check-sitemap.mjs && node check-robots.mjs)
fi
# When this build was made: pages such as the event lists depend on the day.
date -u '+%F %T UTC' > astro/dist/built.txt
