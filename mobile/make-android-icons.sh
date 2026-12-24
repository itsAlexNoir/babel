#!/usr/bin/env bash
# Render the Android launcher icon from the desktop icon's SVG:
#   mobile/make-android-icons.sh                (defaults below)
# Writes into the Capacitor project's res/ folder. Needs rsvg-convert
# (brew install librsvg).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
SVG="${1:-$ROOT/desktop/icon/babel.svg}"
RES="${2:-$ROOT/frontend/android/app/src/main/res}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# The foreground layer is the picture without its rounded tile: Android draws the
# tile itself (the background colour) and masks the whole icon to the launcher's shape.
python3 - "$SVG" "$TMP/foreground.svg" <<'PY'
import re, sys
svg = open(sys.argv[1]).read()
svg = re.sub(r'<g filter="url\(#shadow\)">.*?</g>', '', svg, count=1, flags=re.S)
open(sys.argv[2], 'w').write(svg)
PY

# density -> adaptive layer size (108 dp) and legacy icon size (48 dp)
for spec in mdpi:108:48 hdpi:162:72 xhdpi:216:96 xxhdpi:324:144 xxxhdpi:432:192; do
  IFS=: read -r density layer legacy <<<"$spec"
  dir="$RES/mipmap-$density"
  mkdir -p "$dir"
  rsvg-convert -w "$layer" -h "$layer" "$TMP/foreground.svg" -o "$dir/ic_launcher_foreground.png"
  rsvg-convert -w "$legacy" -h "$legacy" "$SVG" -o "$dir/ic_launcher.png"
  cp "$dir/ic_launcher.png" "$dir/ic_launcher_round.png"
done

# The tile's colour, the middle of its navy gradient.
cat > "$RES/values/ic_launcher_background.xml" <<'XML'
<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="ic_launcher_background">#254A76</color>
</resources>
XML

# The launch screen: plain paper instead of Capacitor's logo.
for f in "$RES"/drawable*/splash.png; do
  magick -size 8x8 xc:'#ffffff' "$f"
done
echo "Android icons written to $RES"
