#!/usr/bin/env bash
# The build command of Cloudflare Workers Builds, run from the repository root.
set -euo pipefail
python3 -m venv /tmp/build
/tmp/build/bin/pip install -q pyyaml rust-just
export PATH="/tmp/build/bin:$PATH"
just install
just build-content
just parity-content
