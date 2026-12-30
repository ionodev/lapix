#!/bin/bash
# release.sh FOLDER: a draft of a release with the downloads in this folder. The last step of .github/workflows/downloads.yml
set -euo pipefail
cd "$1"
files=()
for name in lapix-linux.run lapix-windows.exe lapix-mac-arm64.dmg lapix-mac-x86_64.dmg; do
  sha256sum --check --strict "$name.sha256"
  files+=("$name" "$name.sha256")
done
if [ "$GITHUB_REF_TYPE" = tag ]; then tag="$GITHUB_REF_NAME"; else tag="try-$GITHUB_RUN_ID"; fi
if draft="$(gh release view "$tag" --repo "$GITHUB_REPOSITORY" --json isDraft --jq .isDraft 2>/dev/null)"; then
  if [ "$draft" != true ]; then echo "$tag is published already, and stays as it is"; exit 0; fi
  gh release upload "$tag" --repo "$GITHUB_REPOSITORY" --clobber "${files[@]}"
else
  gh release create "$tag" --repo "$GITHUB_REPOSITORY" --draft --target "$GITHUB_SHA" --title "Lapix ${tag#v}" --notes "" "${files[@]}"
fi
count="$(gh release view "$tag" --repo "$GITHUB_REPOSITORY" --json assets --jq '.assets | length')"
[ "$count" = 8 ] || { echo "the draft has $count files instead of 8"; exit 1; }
echo "the draft $tag is ready"
