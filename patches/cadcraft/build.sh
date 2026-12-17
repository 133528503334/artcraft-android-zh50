#!/usr/bin/env bash
# Build CADCraft (zh50) from pinned upstream source + our patch + our shell.
# Runs in GitHub Actions and locally (needs: git, python3, JDK17, Rust +
# aarch64-linux-android target, cargo-ndk, Android SDK build-tools + NDK).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
UPSTREAM_REPO="https://github.com/storytold/cadcraft"
UPSTREAM_REV="8a193eabb444d06fe85340c44c8df22b85304816"  # v0.22.1
PACKAGE="com.xiaojie.artcraft.cadcraft"
VERSION_NAME="0.22.1-zh50.4"
VERSION_CODE="22015"
ASSET="CADCraft-0.22.1-zh50-arm64.apk"
WORK="$ROOT/upstream/cadcraft"
OUT="$ROOT/output"
mkdir -p "$OUT" "$ROOT/upstream"

# --- 1. pinned upstream + our patch -------------------------------------
if [ ! -d "$WORK/.git" ]; then
  git clone --filter=blob:none "$UPSTREAM_REPO" "$WORK"
fi
git -C "$WORK" fetch --depth 1 origin "$UPSTREAM_REV" 2>/dev/null || git -C "$WORK" fetch origin
git -C "$WORK" checkout -f "$UPSTREAM_REV"
git -C "$WORK" clean -fd src crates apps Cargo.toml
python3 "$ROOT/patches/cadcraft/apply_patch.py" "$WORK"

# --- 1b. zh catalog + CJK font build inputs (storytold, pinned) ----------
# The zh catalog is in-repo (crates/ui-egui/src/i18n/zh.tsv,
# include_str! in i18n.rs); ui-egui/build.rs only verifies its
# shared-row projection against the craft-i18n checkout in
# CRAFT_I18N_DIR (rev in upstream craft-i18n.rev). The Hans glyphs
# must come from crates/fonts/build.rs embedding craft-fonts faces
# (rev pinned as craft-fonts-ref in upstream
# .github/workflows/release.yml) — but upstream build.rs reads only
# fonts/manifest.txt and bars its Hans/Hant faces (Noto Sans CJK
# SC/TC), so no Hans face was embedded and, with the Android
# system-font scan gated out, theme::can_show("zh") was false: the
# app opened in English despite Preference::Chinese. apply_patch.py
# step 3b also reads the opt-in native-only
# fonts/simplified-chinese-manifest.txt (LXGW WenKai Lite, Hans).
# REQUIRED=1 + the greps below make a missing catalog/Hans face a
# build error instead of silently shipping English/tofu.
CRAFT_FONTS_REV="b076417b5880bd4154bd22f00695b1d28c6bea83"
CRAFT_I18N_REV="$(tr -d '[:space:]' < "$WORK/craft-i18n.rev")"
for spec in "craft-i18n $CRAFT_I18N_REV" "craft-fonts $CRAFT_FONTS_REV"; do
  set -- $spec
  dest="$ROOT/upstream/$1-cadcraft"
  if [ ! -d "$dest/.git" ]; then
    git clone --filter=blob:none "https://github.com/storytold/$1" "$dest"
  fi
  git -C "$dest" fetch --depth 1 origin "$2" 2>/dev/null || git -C "$dest" fetch origin
  git -C "$dest" checkout -f "$2"
done
export CRAFT_I18N_DIR="$ROOT/upstream/craft-i18n-cadcraft"
export CRAFT_I18N_REQUIRED=1
export CRAFT_FONTS_DIR="$ROOT/upstream/craft-fonts-cadcraft"
export CRAFT_FONTS_REQUIRED=1
# Evidence chain, fail loud: zh catalog in the pinned upstream, and
# the Hans face the patched fonts/build.rs embeds from craft-fonts.
test -s "$WORK/crates/ui-egui/src/i18n/zh.tsv"
test -s "$CRAFT_FONTS_DIR/fonts/simplified-chinese-manifest.txt"
grep -q "LXGW WenKai Lite" "$CRAFT_FONTS_DIR/fonts/simplified-chinese-manifest.txt"
grep -q "Hans" "$CRAFT_FONTS_DIR/fonts/simplified-chinese-manifest.txt"
test -s "$CRAFT_FONTS_DIR/fonts/lxgw-wenkai-lite/LXGWWenKaiLite-Regular.ttf"
wc -l "$WORK/crates/ui-egui/src/i18n/zh.tsv"

# --- 2. cross-compile the cdylib -----------------------------------------
# Extra cargo features can be passed via CADCRAFT_FEATURES.
FEATURES="${CADCRAFT_FEATURES:-}"
# shellcheck disable=SC2086
(cd "$WORK" && cargo ndk -t arm64-v8a --platform 26 build --release --lib -p cadcraft-android $FEATURES)
SO="$WORK/target/aarch64-linux-android/release/libcadcraft.so"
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
    -e "s/__TITLE__/CADCraft/g" -e "s/__LIB__/cadcraft/g" \
    "$ROOT/android-shell/ShellActivity.java.tmpl" \
    > "$PKG_DIR/src/$(echo "$PACKAGE" | tr . /)/ShellActivity.java"
sed -e "s/__PACKAGE__/$PACKAGE/g" -e "s/__CLASS__/ShellActivity/g" \
    -e "s/__TITLE__/CADCraft/g" -e "s/__LIB__/cadcraft/g" \
    "$ROOT/android-shell/AndroidManifest.xml.tmpl" > "$PKG_DIR/AndroidManifest.xml"

# Original upstream icon, unchanged (user rule 2026-12-16; only the
# launcher gets a new icon). Fails loudly if upstream icon is missing.
python3 "$ROOT/scripts/prepare-icon.py" cadcraft "$WORK" \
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
(cd "$PKG_DIR" && zip -q unsigned.apk classes.dex lib/arm64-v8a/libcadcraft.so)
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
