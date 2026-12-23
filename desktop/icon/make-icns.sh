#!/usr/bin/env bash
# Render an SVG to a macOS .icns file: make-icns.sh in.svg out.icns
# Needs rsvg-convert (brew install librsvg).
set -euo pipefail

SVG="$1"
OUT="$2"
SET="$(mktemp -d)/Babel.iconset"
mkdir -p "$SET"
for size in 16 32 128 256 512; do
  rsvg-convert -w "$size" -h "$size" "$SVG" -o "$SET/icon_${size}x${size}.png"
  rsvg-convert -w $((size * 2)) -h $((size * 2)) "$SVG" -o "$SET/icon_${size}x${size}@2x.png"
done
iconutil -c icns "$SET" -o "$OUT"
rm -rf "$(dirname "$SET")"
