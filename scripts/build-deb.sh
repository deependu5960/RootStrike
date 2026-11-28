#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
npm run tauri:build
bundle_dir="src-tauri/target/release/bundle/deb"
source_artifact=$(find "$bundle_dir" -maxdepth 1 -type f -name '*.deb' -print -quit)
artifact="$bundle_dir/ROOTSTRIKE_0.1.0_amd64.deb"
if [ -z "$source_artifact" ] || [ ! -f "$source_artifact" ]; then
  echo "No Debian package found in $bundle_dir" >&2
  exit 1
fi
if [ "$source_artifact" != "$artifact" ]; then cp "$source_artifact" "$artifact"; fi
sha256sum "$artifact"
