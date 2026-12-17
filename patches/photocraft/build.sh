#!/usr/bin/env bash
# Build PhotoCraft (zh50) from pinned upstream source + our patch + our shell.
# Runs in GitHub Actions and locally (needs: git, python3, JDK17, Rust +
# aarch64-linux-android target, cargo-ndk, Android SDK build-tools + NDK).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
UPSTREAM_REPO="https://github.com/storytold/photocraft"
UPSTREAM_REV="3d66f4ef4448acd3ff969884df052d4b8cacf2f7"  # v0.24.6
PACKAGE="com.xiaojie.artcraft.photocraft"
VERSION_NAME="0.24.6-zh50.2"
VERSION_CODE="24063"
ASSET="PhotoCraft-0.24.6-zh50-arm64.apk"
WORK="$ROOT/upstream/photocraft"
OUT="$ROOT/output"
mkdir -p "$OUT" "$ROOT/upstream"

# --- 1. pinned upstream + our patch -------------------------------------
if [ ! -d "$WORK/.git" ]; then
  git clone --filter=blob:none "$UPSTREAM_REPO" "$WORK"
fi
git -C "$WORK" fetch --depth 1 origin "$UPSTREAM_REV" 2>/dev/null || git -C "$WORK" fetch origin
git -C "$WORK" checkout -f "$UPSTREAM_REV"
git -C "$WORK" clean -fd src crates apps Cargo.toml
python3 "$ROOT/patches/photocraft/apply_patch.py" "$WORK"

# --- 1b. zh catalog + CJK font build inputs (storytold, pinned) ----------
# ui-egui/build.rs embeds the craft-i18n catalogs from CRAFT_I18N_DIR
# (rev in upstream craft-i18n.rev) and crates/text/build.rs embeds
# every craft-fonts face from CRAFT_FONTS_DIR on non-wasm targets
# (rev is upstream's own pin, .github/workflows/release.yml
# craft-fonts-ref). REQUIRED=1 makes a missing catalog/Hans face a
# build error instead of silently shipping English/tofu. The full
# craft-fonts embed makes a large APK, as upstream's native builds.
CRAFT_FONTS_REV="cc9269cd8d8258785dac603fba3122e5d2556795"
CRAFT_I18N_REV="$(tr -d '[:space:]' < "$WORK/craft-i18n.rev")"
for spec in "craft-i18n $CRAFT_I18N_REV" "craft-fonts $CRAFT_FONTS_REV"; do
  set -- $spec
  dest="$ROOT/upstream/$1-photocraft"
  if [ ! -d "$dest/.git" ]; then
    git clone --filter=blob:none "https://github.com/storytold/$1" "$dest"
  fi
  git -C "$dest" fetch --depth 1 origin "$2" 2>/dev/null || git -C "$dest" fetch origin
  git -C "$dest" checkout -f "$2"
done
export CRAFT_I18N_DIR="$ROOT/upstream/craft-i18n-photocraft"
export CRAFT_I18N_REQUIRED=1
export CRAFT_FONTS_DIR="$ROOT/upstream/craft-fonts-photocraft"
export CRAFT_FONTS_REQUIRED=1
# The zh-hans catalog must be in the pinned craft-i18n checkout.
test -f "$CRAFT_I18N_DIR/locales/zh-hans/photocraft.tsv"
test -f "$CRAFT_I18N_DIR/locales/zh-hans/common.tsv"
wc -l "$CRAFT_I18N_DIR/locales/zh-hans/photocraft.tsv" \
      "$CRAFT_I18N_DIR/locales/zh-hans/common.tsv"

# --- 2. cross-compile the cdylib -----------------------------------------
# Upstream rust-version is 1.95 (the MSRV apply_patch.py asserts);
# its rust-toolchain.toml pins a newer channel for upstream CI.
# Override it with the workflow's 1.95.0, which has the Android
# target installed — letting rustup fetch the pinned channel here
# would build without that target. If a craft-libs dependency ever
# needs newer than the declared MSRV, this is the line CI will
# point at and the workflow pin must move instead.
export RUSTUP_TOOLCHAIN="${RUSTUP_TOOLCHAIN:-1.95.0}"
# Extra cargo features can be passed via PHOTOCRAFT_FEATURES.
FEATURES="${PHOTOCRAFT_FEATURES:-}"
# shellcheck disable=SC2086
(cd "$WORK" && cargo ndk -t arm64-v8a --platform 26 build --release --lib -p photocraft-android $FEATURES)
SO="$WORK/target/aarch64-linux-android/release/libphotocraft.so"
test -f "$SO"
if [ -n "${ANDROID_NDK_HOME:-}" ]; then
  STRIP="$(find "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt" -name llvm-strip -type f | head -1 || true)"
  [ -n "$STRIP" ] && "$STRIP" "$SO" || true
fi
ls -lh "$SO"

# --- 3. package APK without Gradle (javac/d8/aapt2/zipalign/apksigner) ---
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
BT="$(ls -d "$SDK"/build-tools/*/ 2>/dev/null | sort -V | tail -1)"
ANDROID_JAR="${ANDROID_JAR:-$(ls "$SDK"/platforms/android-*/android.jar 2>/dev/null | sort -V | tail -1)}"
echo "build-tools: $BT  android.jar: $ANDROID_JAR"
test -x "${BT}aapt2" && test -f "$ANDROID_JAR"

PKG_DIR="$WORK/zh50-apk"
rm -rf "$PKG_DIR" && mkdir -p "$PKG_DIR/classes" "$PKG_DIR/src/$(echo "$PACKAGE" | tr . /)"
sed -e "s/__PACKAGE__/$PACKAGE/g" -e "s/__CLASS__/ShellActivity/g" \
    -e "s/__TITLE__/PhotoCraft/g" -e "s/__LIB__/photocraft/g" \
    "$ROOT/android-shell/ShellActivity.java.tmpl" \
    > "$PKG_DIR/src/$(echo "$PACKAGE" | tr . /)/ShellActivity.java"
sed -e "s/__PACKAGE__/$PACKAGE/g" -e "s/__CLASS__/ShellActivity/g" \
    -e "s/__TITLE__/PhotoCraft/g" -e "s/__LIB__/photocraft/g" \
    "$ROOT/android-shell/AndroidManifest.xml.tmpl" > "$PKG_DIR/AndroidManifest.xml"

# Original upstream icon, unchanged (user rule 2026-12-16; only the
# launcher gets a new icon). Fails loudly if upstream icon is missing.
python3 "$ROOT/scripts/prepare-icon.py" photocraft "$WORK" \
  "$PKG_DIR/res/drawable-nodpi/ic_launcher.png"
"${BT}aapt2" compile --dir "$PKG_DIR/res" -o "$PKG_DIR/res.zip"

javac -source 8 -target 8 -Xlint:-options -encoding UTF-8 \
  -bootclasspath "$ANDROID_JAR" -d "$PKG_DIR/classes" \
  "$PKG_DIR/src/$(echo "$PACKAGE" | tr . /)/ShellActivity.java"
"${BT}d8" --release --min-api 26 --lib "$ANDROID_JAR" --output "$PKG_DIR" \
  $(find "$PKG_DIR/classes" -name '*.class')
"${BT}aapt2" link -o "$PKG_DIR/resources.apk" -I "$ANDROID_JAR" \
  "$PKG_DIR/res.zip" \
  --manifest "$PKG_DIR/AndroidManifest.xml" \
  --min-sdk-version 26 --target-sdk-version 35 \
  --version-code "$VERSION_CODE" --version-name "$VERSION_NAME"
cp "$PKG_DIR/resources.apk" "$PKG_DIR/unsigned.apk"
mkdir -p "$PKG_DIR/lib/arm64-v8a" && cp "$SO" "$PKG_DIR/lib/arm64-v8a/"
(cd "$PKG_DIR" && zip -q unsigned.apk classes.dex lib/arm64-v8a/libphotocraft.so)
"${BT}zipalign" -f -p 4 "$PKG_DIR/unsigned.apk" "$PKG_DIR/aligned.apk"

# Signing: stable keystore via env/secret for releases; local dev keystore
# if present; otherwise a throwaway CI key (pilot artifact only — updates
# signed with a different key cannot install over it, decide before Release).
KEYSTORE="${KEYSTORE:-}"
KS_PASS="${KEYSTORE_PASS:-android}"
KS_ALIAS="${KEYSTORE_ALIAS:-artcraft}"
if [ -z "$KEYSTORE" ] && [ -f "$HOME/workspace/artcraft-android/signing/artcraft.keystore" ]; then
  KEYSTORE="$HOME/workspace/artcraft-android/signing/artcraft.keystore"
fi
if [ -z "$KEYSTORE" ] || [ ! -f "$KEYSTORE" ]; then
  echo "::warning::no stable keystore; generating throwaway pilot key"
  KEYSTORE="$PKG_DIR/pilot.keystore"
  keytool -genkeypair -keystore "$KEYSTORE" -storepass "$KS_PASS" -keypass "$KS_PASS" \
    -alias "$KS_ALIAS" -keyalg RSA -keysize 2048 -validity 3650 \
    -dname "CN=ArtCraft zh50 pilot" >/dev/null 2>&1
fi
"${BT}apksigner" sign --ks "$KEYSTORE" --ks-pass "pass:$KS_PASS" \
  --key-pass "pass:$KS_PASS" --ks-key-alias "$KS_ALIAS" \
  --v2-signing-enabled true --v3-signing-enabled true \
  --out "$OUT/$ASSET" "$PKG_DIR/aligned.apk"
"${BT}apksigner" verify "$OUT/$ASSET"
"${BT}aapt2" dump badging "$OUT/$ASSET" | head -3
ls -lh "$OUT/$ASSET"
echo "OK: $OUT/$ASSET"
