#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/lightcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. LightCraft splits engine/UI (`crates/ui-egui`
library with no eframe dependency, web shell constructs
`LightcraftApp` directly), so Android gets a small new crate
`apps/lightcraft-android` (our android_main.rs).

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")` (225 sites).
     The UI crate has no browser APIs (asserted), and the widened
     configuration is the one upstream's web build compiles: no
     craft-update updater, no agents link, no desktop OS-font
     fallback (fonts install from the embedded craft-fonts faces,
     which is how the Hans face reaches the UI), render/import jobs
     inline instead of on worker threads. The engine is NOT widened:
     Android takes its native paths (filesystem hooks, catalog,
     preview cache), as desktop does.
  2. crates/ui-egui/Cargo.toml: gate the not-wasm table
     (craft-update + craft automation-agents) away from Android.
     No rfd/arboard anywhere in ui-egui/engine; eframe accesskit is
     desktop-app-only upstream and the Android crate never enables
     it (NativeActivity-incompatible — AniCraft lesson). No
     wayland/x11/clipboard features are enabled either.
  3. House rules: UiState default language zh-Hans on Android
     (android_main also forces it after loading saved state; the
     in-repo locales/zh-hans.json catalog is compiled in upstream).
     Interface 50% has no upstream preference to patch — android_main
     forces egui zoom 0.5. The XWayland shell-backend probe in
     try_install_framework (cfg unix-not-macos, which Android would
     otherwise take) is gated off Android.
  4. Root Cargo.toml already has unsafe_code = "deny" (asserted, no
     edit needed for env::set_var under #[allow(unsafe_code)]).
  5. Install apps/lightcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity),
     winit pinned to upstream's fork rev. Engine features sam/denoise
     stay off (as in the web build), so no candle/faer ML stack.
     `apps/*` glob picks the crate up.

The CJK font is a build input wired in build.sh (CRAFT_FONTS_DIR at
upstream's pinned craft-fonts rev; crates/engine/build.rs embeds
Noto Sans CJK SC on native targets and CRAFT_FONTS_REQUIRED=1 makes
a missing Hans face a build error). Every anchored edit asserts;
re-running is idempotent. First-compile unknowns (craft facade on
Android, craft-sqlite/fetch/faces native deps, codecs AVIF/JXL,
wgpu Vulkan) are expected CI iteration.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
WIDENED = 'any(target_arch = "wasm32", target_os = "android")'
PLACEHOLDER = "\x00zh50-widened\x00"


def edit(rel, pairs):
    p = UP / rel
    text = p.read_text(encoding="utf-8")
    for old, new in pairs:
        if old in text:
            text = text.replace(old, new, 1)
        elif new in text:
            print(f"already patched {rel}: {old[:60]!r}…")
        else:
            raise SystemExit(f"PATCH ANCHOR MISSING in {rel}: {old[:120]!r}")
    p.write_text(text, encoding="utf-8")
    print(f"patched {rel}")


# --- 1. widen wasm cfgs in the UI crate ----------------------------------
count = 0
for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    text = rs.read_text(encoding="utf-8")
    # Protect already-widened sites so re-running does not nest them.
    protected = text.replace(WIDENED, PLACEHOLDER)
    n = protected.count(WASM)
    if n:
        widened = protected.replace(WASM, WIDENED).replace(PLACEHOLDER, WIDENED)
        rs.write_text(widened, encoding="utf-8")
        count += n
print(f"widened {count} wasm cfg sites in crates/ui-egui to include android")

for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    text = rs.read_text(encoding="utf-8")
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen", "rfd::", "arboard"):
        if bad in text:
            raise SystemExit(f"DESKTOP/BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 2. gate desktop deps -------------------------------------------------
# DroppedFile trait shape differs wasm vs native; keep native impl.
edit("crates/ui-egui/src/state.rs", [
    (f'#[cfg(not({WIDENED}))]\n    fn bytes(&self)',
     '#[cfg(not(target_arch = "wasm32"))]\n    fn bytes(&self)'),
    (f'#[cfg({WIDENED})]\n    fn bytes_async(&self)',
     '#[cfg(target_arch = "wasm32")]\n    fn bytes_async(&self)'),
])

edit("crates/ui-egui/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
])

# --- 3. house-rule defaults + XWayland probe ------------------------------
edit("crates/ui-egui/src/state.rs", [
    ("            language: crate::i18n::default_language(),",
     "            language: if cfg!(target_os = \"android\") {\n"
     "                crate::i18n::Locale::ZhHans\n"
     "            } else {\n"
     "                crate::i18n::default_language()\n"
     "            },"),
])
edit("crates/ui-egui/src/app.rs", [
    ('        #[cfg(all(unix, not(target_os = "macos")))]\n'
     '        let shell = if std::env::var_os("DISPLAY").is_some()',
     '        #[cfg(all(unix, not(target_os = "macos"), not(target_os = "android")))]\n'
     '        let shell = if std::env::var_os("DISPLAY").is_some()'),
])

# --- 4. root: unsafe_code already deny ------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
if 'unsafe_code = "deny"' not in root_cargo:
    raise SystemExit('root Cargo.toml: unsafe_code = "deny" not found; check lints')

# --- 5. install the Android crate ----------------------------------------
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit(?:\.git)?", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/lightcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/lightcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/clipboard/links. Engine sam and
# denoise features stay off, as in upstream's web build.
[package]
name = "lightcraft-android"
description = "LightCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "lightcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
lightcraft-engine = {{ workspace = true }}
lightcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity"] }}
serde_json = {{ workspace = true }}
log = {{ workspace = true }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/lightcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 LightCraft patch applied OK")
