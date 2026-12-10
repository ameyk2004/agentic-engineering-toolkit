#!/usr/bin/env bash
# One-time setup for the PNG renderer (lets Claude look at its own diagram).
# Builds an offline Excalidraw bundle into <skill>/.renderer, copies its fonts
# and the ELK.js layout engine next to it, and makes sure Playwright + Chromium
# are available. Safe to re-run: rebuilds only when .renderer/BUILD is missing
# or stale (FORCE=1 to rebuild anyway).
#
# .renderer/ afterwards (~22 MB, no node_modules):
#   bundle.js        window.exportToSvg / exportToBlob / restoreElements /
#                    getCommonBounds / EXCALIDRAW_FONT_FAMILY  (@excalidraw/excalidraw 0.18.1)
#   fonts/           the woff2 files exportToSvg inlines
#   elk.bundled.js   elkjs 0.12.2 (scripts/layout.py, scripts/elk_run.cjs) + ELK-LICENSE.md
#   BUILD            build id, so a changed recipe triggers a rebuild
set -euo pipefail
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
R="$SKILL_DIR/.renderer"
BUILD_ID="excalidraw@0.18.1+react@18.3.1+esbuild@0.25.0+elkjs@0.12.2 exports=svg,blob,restore,bounds,fonts r2"
mkdir -p "$R"

if [ "${FORCE:-}" = 1 ] || [ ! -f "$R/bundle.js" ] || [ ! -f "$R/elk.bundled.js" ] \
   || [ ! -d "$R/fonts" ] || [ "$(cat "$R/BUILD" 2>/dev/null)" != "$BUILD_ID" ]; then
  command -v npm >/dev/null || { echo "✗ npm not found (needs node ≥18)"; exit 1; }
  W="$(mktemp -d "${TMPDIR:-/tmp}/visualize-build.XXXXXX")"   # node_modules never lands in the skill
  trap 'rm -rf "$W"' EXIT
  echo "→ building Excalidraw bundle + ELK in $W"
  cd "$W"
  echo '{"name":"visualize-renderer","private":true}' > package.json
  npm install --no-audit --no-fund --loglevel=error \
    @excalidraw/excalidraw@0.18.1 react@18.3.1 react-dom@18.3.1 esbuild@0.25.0 elkjs@0.12.2 >/dev/null
  cat > entry.js <<'JS'
import { exportToSvg, exportToBlob, restoreElements, getCommonBounds, FONT_FAMILY } from "@excalidraw/excalidraw";
Object.assign(window, { exportToSvg, exportToBlob, restoreElements, getCommonBounds, EXCALIDRAW_FONT_FAMILY: FONT_FAMILY });
JS
  npx --no-install esbuild entry.js --bundle --format=iife --minify --outfile=bundle.js \
    --define:process.env.NODE_ENV='"production"' --log-level=error
  cp bundle.js "$R/bundle.js.tmp" && mv -f "$R/bundle.js.tmp" "$R/bundle.js"
  rm -rf "$R/fonts" && cp -r node_modules/@excalidraw/excalidraw/dist/prod/fonts "$R/fonts"
  cp node_modules/elkjs/lib/elk.bundled.js "$R/elk.bundled.js"
  cp node_modules/elkjs/LICENSE.md "$R/ELK-LICENSE.md"
  rm -f "$R/page.html" "$R/package.json" "$R/package-lock.json" "$R/entry.js"   # leftovers of the old in-place build
  rm -rf "$R/node_modules"
  echo "$BUILD_ID" > "$R/BUILD"
  cd "$SKILL_DIR"
fi

PY="${PYTHON:-python3}"
if ! "$PY" -c "import playwright" 2>/dev/null; then
  echo "→ installing playwright for $PY"
  "$PY" -m pip install --user playwright 2>/dev/null || "$PY" -m pip install --user --break-system-packages playwright
fi
"$PY" -m playwright install chromium >/dev/null
echo "✓ renderer ready: $R"
