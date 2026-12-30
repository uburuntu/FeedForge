#!/usr/bin/env bash
# Rebuild old studies without mixing a new compiler into their source manifests.
set -euo pipefail
cd "$(dirname "$0")/.."
base=4e7e085da685c445cf75e65185516acc4af4a9ea
dest=${1:-out/itch-history}

if ! git cat-file -e "$base^{commit}" 2>/dev/null; then
    echo "Historical sources unavailable. In a Git clone run: git fetch origin $base" >&2
    exit 1
fi

# Require a new directory so stale files cannot enter fingerprint checks.
mkdir -p "$(dirname "$dest")"
mkdir "$dest"
git archive "$base" -- src/feedforgec include/feedforge generated/include \
    tests/fixtures/itch50 tests/reference schemas pipelines | tar -xf - -C "$dest"
git archive HEAD -- assets/selectivity.svg research/dashboard.{css,py} \
    research/itch-{comparison,performance,acceleration,sparse,adaptive,dense,latency,locality} \
    | tar -xf - -C "$dest"
