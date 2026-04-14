#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MIRROR_DIR="$ROOT_DIR/pydantic-ai-doc"
UPSTREAM_REPO_URL="https://github.com/pydantic/pydantic-ai.git"
UPSTREAM_BRANCH="main"
TMP_DIR="$(mktemp -d)"
CLONE_DIR="$TMP_DIR/pydantic-ai"

cleanup() {
  rm -rf "$TMP_DIR"
}

trap cleanup EXIT

echo "Cloning $UPSTREAM_REPO_URL#$UPSTREAM_BRANCH with sparse checkout..."
git clone \
  --depth 1 \
  --branch "$UPSTREAM_BRANCH" \
  --filter=blob:none \
  --sparse \
  "$UPSTREAM_REPO_URL" \
  "$CLONE_DIR"

git -C "$CLONE_DIR" sparse-checkout set --no-cone docs

UPSTREAM_COMMIT="$(git -C "$CLONE_DIR" rev-parse HEAD)"
UPSTREAM_COMMIT_TIMESTAMP="$(git -C "$CLONE_DIR" show -s --format=%cI HEAD)"

mkdir -p "$MIRROR_DIR"
rsync -a --delete "$CLONE_DIR/docs/" "$MIRROR_DIR/"

cat > "$MIRROR_DIR/.upstream-sync.json" <<EOF
{
  "source_repository": "https://github.com/pydantic/pydantic-ai",
  "source_branch": "$UPSTREAM_BRANCH",
  "source_subdirectory": "docs",
  "synced_from_commit": "$UPSTREAM_COMMIT",
  "upstream_commit_timestamp": "$UPSTREAM_COMMIT_TIMESTAMP"
}
EOF

echo "Synced pydantic-ai docs at commit $UPSTREAM_COMMIT into $MIRROR_DIR"
