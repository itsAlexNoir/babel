#!/usr/bin/env bash
# Build Babel.app for this Mac and, with --install, copy it to /Applications.
#
#   desktop/build-macos-app.sh            # writes desktop/dist/Babel.app
#   desktop/build-macos-app.sh --install  # and installs it
#
# Needs: node/npm, uv, and (for photo scanning at run time) Homebrew tesseract.
set -euo pipefail

DESKTOP="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$DESKTOP")"
BUILD="$DESKTOP/build"
mkdir -p "$BUILD"

echo "==> Building the frontend (static)"
(cd "$ROOT/frontend" && npm ci --silent && BABEL_TARGET=desktop npm run build)

echo "==> Building the icon"
"$DESKTOP/icon/make-icns.sh" "$DESKTOP/icon/babel.svg" "$BUILD/Babel.icns"

# On first run the app copies the catalogue from this repo's data_library/
# (the one Docker and dev runs use) into ~/Library/Application Support/Babel.
printf '{"legacy_data_dir": "%s"}\n' "$ROOT/data_library" > "$BUILD/babel_build.json"

echo "==> Packaging Babel.app"
(cd "$ROOT/backend" && uv sync --group desktop --quiet && \
  uv run --group desktop pyinstaller --noconfirm --clean \
    --workpath "$BUILD/pyinstaller" --distpath "$DESKTOP/dist" "$DESKTOP/babel.spec")

APP="$DESKTOP/dist/Babel.app"
echo "==> Signing (ad hoc, for this Mac)"
codesign --force --deep --sign - "$APP"

if [[ "${1:-}" == "--install" ]]; then
  if pgrep -xq Babel; then
    echo "Babel is running. Quit it and run this script again." >&2
    exit 1
  fi
  echo "==> Installing to /Applications"
  rm -rf /Applications/Babel.app
  cp -R "$APP" /Applications/
  echo "Installed /Applications/Babel.app"
else
  echo "Built $APP"
fi
