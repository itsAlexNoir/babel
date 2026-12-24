#!/usr/bin/env bash
# Build Babel's Android app (an APK you install from a file, no Play Store).
#
#   mobile/build-apk.sh                 # release APK, signed with your key -> mobile/dist/Babel.apk
#   mobile/build-apk.sh --install       # ... and install it on the USB-connected phone
#   mobile/build-apk.sh --debug         # unsigned-for-release debug build (for testing)
#
# Needs: node/npm, the Android SDK (Android Studio's), and a JDK 21.
#   brew install --cask temurin@21     (or any JDK 21 under ~/Library/Java/JavaVirtualMachines)
#
# Your signing key lives OUTSIDE the repo, in ~/.babel-signing/. Its password is
# kept in the macOS Keychain. Back the folder up: without the same key, a new
# version cannot be installed over the old one (you would have to uninstall
# first, which erases the phone's catalogue; sync before you do).
set -euo pipefail

MOBILE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$MOBILE")"
FRONTEND="$ROOT/frontend"
DIST="$MOBILE/dist"
KEYDIR="$HOME/.babel-signing"
KEYSTORE="$KEYDIR/babel-release.keystore"
KEYCHAIN_SERVICE="babel-android-keystore"

VARIANT=release
INSTALL=0
for arg in "$@"; do
  case "$arg" in
    --debug) VARIANT=debug ;;
    --install) INSTALL=1 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

# --- Toolchain -------------------------------------------------------------
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
if [[ ! -d "$ANDROID_HOME/platforms" ]]; then
  echo "Android SDK not found at $ANDROID_HOME. Install Android Studio, or set ANDROID_HOME." >&2
  exit 1
fi
if ! JAVA_HOME="$(/usr/libexec/java_home -v 21 2>/dev/null)"; then
  echo "JDK 21 not found. Install it with: brew install --cask temurin@21" >&2
  exit 1
fi
export JAVA_HOME
ADB="$ANDROID_HOME/platform-tools/adb"

# --- Signing key (release only) -------------------------------------------
if [[ "$VARIANT" == release ]]; then
  if [[ ! -f "$KEYSTORE" ]]; then
    echo "==> Creating your signing key in $KEYDIR (first release build only)"
    mkdir -p "$KEYDIR"
    chmod 700 "$KEYDIR"
    PASSWORD="$(openssl rand -hex 24)"
    "$JAVA_HOME/bin/keytool" -genkeypair -keystore "$KEYSTORE" -alias babel \
      -keyalg RSA -keysize 4096 -validity 36500 \
      -storepass "$PASSWORD" -keypass "$PASSWORD" \
      -dname "CN=Babel, O=Babel" >/dev/null
    security add-generic-password -U -a "$USER" -s "$KEYCHAIN_SERVICE" -w "$PASSWORD"
    chmod 600 "$KEYSTORE"
    echo
    echo "    IMPORTANT: back up $KEYDIR and your Keychain item \"$KEYCHAIN_SERVICE\"."
    echo "    Without that key you cannot update the app in place."
    echo
  fi
  BABEL_KEYSTORE_PASSWORD="$(security find-generic-password -a "$USER" -s "$KEYCHAIN_SERVICE" -w)"
  export BABEL_KEYSTORE="$KEYSTORE" BABEL_KEYSTORE_PASSWORD
fi

# --- Web app and native project -------------------------------------------
echo "==> Building the app (BABEL_TARGET=android)"
cd "$FRONTEND"
# The OCR files are only for the phone: take them out of static/ afterwards so the
# desktop build (which copies static/ too) does not bundle them.
trap 'rm -rf "$FRONTEND/static/tesseract"' EXIT
npm ci --silent
node scripts/copy-ocr-assets.mjs
BABEL_TARGET=android npm run build --silent
npx cap sync android

echo "==> Building the $VARIANT APK"
cd "$FRONTEND/android"
if [[ "$VARIANT" == release ]]; then
  ./gradlew --no-daemon --quiet assembleRelease
  APK="app/build/outputs/apk/release/app-release.apk"
else
  ./gradlew --no-daemon --quiet assembleDebug
  APK="app/build/outputs/apk/debug/app-debug.apk"
fi

mkdir -p "$DIST"
OUT="$DIST/Babel.apk"
[[ "$VARIANT" == debug ]] && OUT="$DIST/Babel-debug.apk"
cp "$APK" "$OUT"
echo "Built $OUT"

# --- Install ---------------------------------------------------------------
if [[ "$INSTALL" == 1 ]]; then
  "$MOBILE/install-on-phone.sh" "$OUT"
fi
