#!/usr/bin/env bash
# Install Babel's APK on the USB-connected phone, keeping its data:
#   mobile/install-on-phone.sh [path/to/Babel.apk]
set -euo pipefail

MOBILE="$(cd "$(dirname "$0")" && pwd)"
APK="${1:-$MOBILE/dist/Babel.apk}"
ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
ADB="$(command -v adb || echo "$ANDROID_HOME/platform-tools/adb")"

[[ -f "$APK" ]] || { echo "No APK at $APK. Run mobile/build-apk.sh first." >&2; exit 1; }
[[ -x "$ADB" ]] || { echo "adb not found. Install Android Studio, or: brew install --cask android-platform-tools" >&2; exit 1; }

# BABEL_ADB_SERIAL picks the phone when several devices are attached.
SERIAL="${BABEL_ADB_SERIAL:-}"
if [[ -z "$SERIAL" ]]; then
  READY=$("$ADB" devices | awk 'NR>1 && $2=="device" {print $1}')
  case "$(printf '%s\n' "$READY" | grep -c .)" in
    0)
      echo "No phone found. Connect it with a USB cable and turn on USB debugging" >&2
      echo "(Settings > About phone > tap Build number 7 times; then Developer options > USB debugging)." >&2
      "$ADB" devices | awk 'NR>1 && $2=="unauthorized" {print "The phone is waiting for you to tap Allow on its screen."}' >&2
      exit 1 ;;
    1) SERIAL="$READY" ;;
    *) echo "More than one device is attached. Set BABEL_ADB_SERIAL to one of:" >&2; echo "$READY" >&2; exit 1 ;;
  esac
fi

echo "==> Installing on $SERIAL"
# -r keeps the app's data when the signing key is the same. If Android refuses
# because the key differs, the old app must be uninstalled first (that erases its
# catalogue: run "Sync with phone" on the Mac before).
"$ADB" -s "$SERIAL" install -r "$APK"
echo "Installed. Open Babel on the phone, or press \"Sync with phone\" in the desktop app."
