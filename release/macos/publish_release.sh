#!/usr/bin/env bash
# End-to-end macOS release pipeline:
#   clean-tree & lint check -> build/sign/notarize DMG -> run strict 101-test native acceptance
#   against the EXACT Chromium binary inside Moltskin.app -> archive raw evidence -> GitHub Release.
#
# Usage:
#   ./release/macos/publish_release.sh [--dry-run] [--skip-build] [--prerelease] [--unsigned]
#
# --unsigned publishes an ad-hoc signed, non-notarized DMG when no Developer ID is available: Gatekeeper
# assessment is replaced by a strict codesign check and the release notes say the build is not notarized.
#
# Prerequisites:
#   1. Bump __version__ in moltskin/__init__.py, align README*.md / NOTICE, commit & push to main.
#   2. Ensure compiled Moltskin Chromium matching chromium/upstream.json exists in out/Moltskin.
#   3. Ensure gh CLI is authenticated and Keychain has Developer ID + notary profile.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

DRY_RUN=0
SKIP_BUILD=0
UNSIGNED=0
PRERELEASE_FLAG="--prerelease"

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --skip-build) SKIP_BUILD=1 ;;
    --unsigned) UNSIGNED=1 ;;
    --stable) PRERELEASE_FLAG="" ;;
    --prerelease) PRERELEASE_FLAG="--prerelease" ;;
    *)
      echo "Unknown flag: $arg" >&2
      exit 2
      ;;
  esac
done

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/moltskin/__init__.py")"
TAG="v${VERSION}"
# Publish to the repository this checkout pushes to (owner/name from the origin remote).
REPO="${MOLTSKIN_RELEASE_REPO:-$(git remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')}"
ARCH="$(uname -m)"
ARCH_LABEL="$([[ "$ARCH" == "x86_64" ]] && echo Intel || echo "Apple Silicon")"
DMG_PATH="$ROOT/dist/Moltskin-${VERSION}-macOS-${ARCH}.dmg"
SHA_PATH="${DMG_PATH}.sha256"
APP_CHROMIUM="$ROOT/dist/Moltskin.app/Contents/Resources/Moltskin Browser.app/Contents/MacOS/Chromium"
EVIDENCE_DIR="$ROOT/data/evidence-${TAG}-macos-${ARCH}"
EVIDENCE_TAR="$ROOT/data/moltskin-evidence-${TAG}-macos-${ARCH}.tar.gz"

echo "==> [1/6] Checking clean git tree & offline lint gate for ${TAG}..."
if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "ERROR: Tracked files have uncommitted changes. Commit & push before releasing." >&2
  git status --short
  exit 1
fi
uv tool run ruff check --select E9,F chromium moltskin tests
uv run python -m compileall -q chromium moltskin tests

if [[ "$SKIP_BUILD" -eq 0 ]]; then
  echo "==> [2/6] Building, signing & notarizing ${DMG_PATH}..."
  ./release/macos/build_dmg.sh
else
  echo "==> [2/6] Skipping build_dmg.sh (--skip-build); verifying existing artifacts..."
fi

if [[ ! -f "$DMG_PATH" || ! -f "$SHA_PATH" || ! -x "$APP_CHROMIUM" ]]; then
  echo "ERROR: Expected release artifacts missing ($DMG_PATH / $APP_CHROMIUM)." >&2
  exit 1
fi

if [[ "$UNSIGNED" -eq 1 ]]; then
  echo "==> [3/6] Unsigned build: verifying the ad-hoc signature of the packaged app (no Gatekeeper/notarization)..."
  codesign --verify --deep --strict --verbose=2 "$ROOT/dist/Moltskin.app"
else
  echo "==> [3/6] Assessing macOS Gatekeeper signature..."
  spctl --assess --type open --context context:primary-signature -v "$DMG_PATH"
fi

echo "==> [4/6] Running strict native acceptance directly on packaged Chromium binary..."
rm -rf "$EVIDENCE_DIR" "$EVIDENCE_TAR"
uv run python chromium/run_native_acceptance.py \
  --binary "$APP_CHROMIUM" \
  --package "$DMG_PATH" \
  --evidence-dir "$EVIDENCE_DIR" \
  --min-capabilities 31 \
  --min-tests 100 \
  --build-command "gn gen out/Moltskin && autoninja -C out/Moltskin chrome && ./release/macos/build_dmg.sh"

echo "==> [5/6] Archiving raw evidence bundle..."
tar -czf "$EVIDENCE_TAR" -C "$ROOT/data" "evidence-${TAG}-macos-${ARCH}"
ls -lh "$DMG_PATH" "$SHA_PATH" "$EVIDENCE_TAR"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "==> [6/6] Dry-run complete. Artifacts & evidence ready; skipping GitHub Release publish."
  exit 0
fi

echo "==> [6/6] Publishing GitHub Release ${TAG}..."
CHROMIUM_VER="$(uv run python -c 'import json; print(json.load(open("chromium/upstream.json"))["version"])')"
if [[ "$UNSIGNED" -eq 1 ]]; then
  SIGNING_NOTE="ad-hoc signed, **not** Developer ID signed or Apple notarized; on first launch right-click › Open, or run \`xattr -dr com.apple.quarantine /Applications/Moltskin.app\`"
else
  SIGNING_NOTE="Developer ID signed, Apple notarized & stapled, \`spctl --assess\` accepted"
fi
NOTES_FILE="$(mktemp "${TMPDIR:-/tmp}/moltskin-release-notes.XXXXXX.md")"
# arm64 and x86_64 share one release, so the evidence files carry the architecture in their names.
ASSET_DIR="$(mktemp -d "${TMPDIR:-/tmp}/moltskin-release-assets.XXXXXX")"
trap 'rm -rf "$NOTES_FILE" "$NOTES_FILE.merged" "$ASSET_DIR"' EXIT
MANIFEST_ASSET="$ASSET_DIR/build-manifest-macos-${ARCH}.json"
REPORT_ASSET="$ASSET_DIR/acceptance-report-macos-${ARCH}.md"
cp "$EVIDENCE_DIR/build-manifest.json" "$MANIFEST_ASSET"
cp "$EVIDENCE_DIR/acceptance-report.md" "$REPORT_ASSET"
SECTION_BEGIN="<!-- moltskin-release-section:macos-${ARCH} -->"
SECTION_END="<!-- /moltskin-release-section:macos-${ARCH} -->"
cat > "$NOTES_FILE" <<EOF
${SECTION_BEGIN}
## Moltskin ${TAG} (Chromium ${CHROMIUM_VER})

- **macOS ${ARCH_LABEL} (\`${ARCH}\`) Installer**: \`$(basename "$DMG_PATH")\` (${SIGNING_NOTE})
- **SHA-256**: \`$(awk '{print $1}' "$SHA_PATH")\`
- **Attached Raw Evidence**: \`$(basename "$MANIFEST_ASSET")\`, \`$(basename "$REPORT_ASSET")\`, \`$(basename "$EVIDENCE_TAR")\` (contains \`junit.xml\`, \`pytest.log\`, \`build-manifest.json\`, and JSON/Markdown reports)

---

$(cat "$EVIDENCE_DIR/acceptance-report.md")
${SECTION_END}
EOF

if gh release view "$TAG" -R "$REPO" >/dev/null 2>&1; then
  gh release upload "$TAG" -R "$REPO" \
    "$DMG_PATH" "$SHA_PATH" "$EVIDENCE_TAR" "$MANIFEST_ASSET" "$REPORT_ASSET" \
    --clobber
  # arm64 and x86_64 publish to the same tag from their own Macs. Replace this
  # architecture's marked section (a re-upload changes its SHA-256 and report),
  # append it when absent, and leave the other architecture's section untouched.
  gh release view "$TAG" -R "$REPO" --json body -q .body > "$NOTES_FILE.merged"
  uv run python - "$NOTES_FILE.merged" "$NOTES_FILE" "$SECTION_BEGIN" "$SECTION_END" <<'PY'
import sys
from pathlib import Path

body_path, section_path, begin, end = sys.argv[1:]
body = Path(body_path).read_text(encoding="utf-8").strip()
section = Path(section_path).read_text(encoding="utf-8").strip()
start, stop = body.find(begin), body.find(end)
if start != -1 and stop > start:
    body = body[:start] + section + body[stop + len(end):]
else:
    body = f"{body}\n\n{section}" if body else section
Path(body_path).write_text(body.strip() + "\n", encoding="utf-8")
PY
  gh release edit "$TAG" -R "$REPO" --notes-file "$NOTES_FILE.merged"
else
  # shellcheck disable=SC2086
  gh release create "$TAG" -R "$REPO" \
    "$DMG_PATH" "$SHA_PATH" "$EVIDENCE_TAR" "$MANIFEST_ASSET" "$REPORT_ASSET" \
    $PRERELEASE_FLAG \
    --target main \
    --title "Moltskin ${TAG} (Chromium ${CHROMIUM_VER})" \
    --notes-file "$NOTES_FILE"
fi

echo "==> Verifying public download URL returns HTTP 200..."
DMG_URL="https://github.com/${REPO}/releases/download/${TAG}/$(basename "$DMG_PATH")"
HTTP_STATUS="$(curl -sIL -o /dev/null -w '%{http_code}' "$DMG_URL")"
if [[ "$HTTP_STATUS" != "200" ]]; then
  echo "FAIL: $DMG_URL returned HTTP $HTTP_STATUS (is the repository private?)." >&2
  exit 1
fi
echo "==> Release ${TAG} published & verified ($DMG_URL -> HTTP 200)."
