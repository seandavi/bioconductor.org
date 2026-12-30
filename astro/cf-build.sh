#!/usr/bin/env bash
# The build command of Cloudflare Workers Builds, run from the repository root.
set -euo pipefail
# Not in Cloudflare's build image; `just assets` uses it.
command -v rsync >/dev/null || { apt-get update -qq && apt-get install -y -qq rsync; }
python3 -m venv /tmp/build
/tmp/build/bin/pip install -q pyyaml rust-just
export PATH="/tmp/build/bin:$PATH"
just install
just build-content
just parity-content
