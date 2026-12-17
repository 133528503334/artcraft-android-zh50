#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/vectorcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. VectorCraft splits engine/UI (`crates/ui-egui`
library, desktop/web shells construct `VectorcraftApp` directly), so
Android gets a small new crate `apps/vectorcraft-android` (our
android_main.rs), mirroring the web shell's construction (craft embed
install, interface fonts, host) plus the desktop shell's settings
store in the app-private folder.

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")` (230 sites).
     The UI crate has no browser APIs (asserted), and the widened
     configuration is the one upstream's web build compiles: no
     craft-update updater, no agents module, no language-pack
     installer, no folder picker. The engine and below are NOT
     widened: Android takes their native paths (filesystem, recovery
     folder store, plug-in threads, HEIF parallel decode), as desktop
     does. Two spots are un-widened again because Android is native
     there, not web:
       - ui_fonts.rs: the native branch (embedded craft faces +
         SystemCandidates on-demand lookup). The web branch names
         `vectorcraft_text::SERVED_FONTS`, which text only exports on
         wasm32, and its faces are fetched from a server Android
         does not have; the embedded craft-fonts faces (build.sh
         sets CRAFT_FONTS_DIR, native targets embed them all, Noto
         Sans CJK SC included) draw the Hans interface instead.
       - i18n.rs: `offered_codes` stays native (every catalog
         offered; the web restriction exists because browsers lack
         the installed-font fallback) and `interface_face_scripts`
         does not name SERVED_FONTS.
  2. crates/ui-egui/Cargo.toml: gate the not-wasm table (craft
     dialogs/update/automation-agents/control-agents + chrono clock)
     away from Android, and extend the wasm table (web-time, which
     the widened status-bar UTC clock reads; web-time re-exports
     std::time off wasm) to Android. No rfd/arboard anywhere in the
     crates below the desktop app; eframe accesskit is desktop/web
     only upstream and the Android crate never enables it
     (NativeActivity-incompatible — AniCraft lesson). No
     wayland/x11/clipboard features are enabled either.
  3. House rules: engine prefs defaults language zh-hans + ui_scaling
     0.5 on Android (upstream in-repo zh-hans.tsv, 10783 rows, is
     compiled in by ui-egui's build.rs); android_main also forces
     both after loading saved settings. The 75% floor widens to 50%
     in all three places that enforce it: applied_ui_scaling's clamp
     (app.rs), the Preferences slider (prefs_dialog/model.rs) and
     the pref command's range (engine cmd/prefscmds.rs).
  4. Root Cargo.toml already has unsafe_code = "deny" (asserted, no
     edit needed for env::set_var under #[allow(unsafe_code)]).
     rust-version is 1.95 at the pinned tag, matching the workflow
     pin; no per-app toolchain change is needed.
  5. Install apps/vectorcraft-android/{Cargo.toml,src/lib.rs}:
     cdylib, eframe android-native-activity (matches our
     ShellActivity), winit pinned to upstream's fork rev. Engine
     features bundled-fonts + heif, as both upstream apps enable.
     `apps/*` glob picks the crate up.

The CJK font is a build input wired in build.sh (CRAFT_FONTS_DIR at
upstream's pinned craft-fonts rev; crates/text/build.rs embeds Noto
Sans CJK SC on native targets and CRAFT_FONTS_REQUIRED=1 makes a
missing Hans face a build error). Every anchored edit asserts;
re-running is idempotent. First-compile unknowns (craft facade
features on Android, platform-clipboard/font-catalog-system gating
inside craft-libs, getrandom/keyring-core in the engine, heic-rs,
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

# Android is native for fonts/language offering, not web (see docstring).
edit("crates/ui-egui/src/ui_fonts.rs", [
    (f'    #[cfg(not({WIDENED}))]\n    {{\n        fonts.on_demand(Arc::new(craft::ui::fonts::SystemCandidates))',
     '    #[cfg(not(target_arch = "wasm32"))]\n    {\n        fonts.on_demand(Arc::new(craft::ui::fonts::SystemCandidates))'),
    (f'    #[cfg({WIDENED})]\n    {{\n        // The fetcher (`BrowserFetcher`) lives in the web app',
     '    #[cfg(target_arch = "wasm32")]\n    {\n        // The fetcher (`BrowserFetcher`) lives in the web app'),
])
edit("crates/ui-egui/src/i18n.rs", [
    (f'    #[cfg({WIDENED})]\n    let served = vectorcraft_text::SERVED_FONTS.iter().map(|f| f.scripts);\n'
     f'    #[cfg(not({WIDENED}))]\n    let served = std::iter::empty();',
     '    #[cfg(target_arch = "wasm32")]\n    let served = vectorcraft_text::SERVED_FONTS.iter().map(|f| f.scripts);\n'
     '    #[cfg(not(target_arch = "wasm32"))]\n    let served = std::iter::empty();'),
    (f'let offered = offered_codes(cfg!({WIDENED}), &interface_face_scripts());',
     'let offered = offered_codes(cfg!(target_arch = "wasm32"), &interface_face_scripts());'),
])

# --- 2. gate desktop deps -------------------------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
    # web-time backs the widened status-bar UTC clock on Android too
    # (chrono's clock is in the table gated away above).
    ("[target.'cfg(target_arch = \"wasm32\")'.dependencies]",
     "[target.'cfg(any(target_arch = \"wasm32\", target_os = \"android\"))'.dependencies]"),
])

# --- 3. house-rule defaults + scale floor --------------------------------
edit("crates/engine/src/prefs.rs", [
    ("            ui_scaling: 1.0,",
     "            ui_scaling: if cfg!(target_os = \"android\") { 0.65 } else { 1.0 },"),
    ('            interface_language: s("auto"),',
     '            interface_language: if cfg!(target_os = "android") { s("zh-hans") } else { s("auto") },'),
])
edit("crates/ui-egui/src/app.rs", [
    ("saved.clamp(0.75, 2.0)", "saved.clamp(0.5, 2.0)"),
])
edit("crates/ui-egui/src/prefs_dialog/model.rs", [
    ('"uiScaling" => self.slider(ui, key, 0.75..=2.0, 0.05, Some(UnitKind::Times), |v| json!(v)),',
     '"uiScaling" => self.slider(ui, key, 0.5..=2.0, 0.05, Some(UnitKind::Times), |v| json!(v)),'),
])
edit("crates/engine/src/cmd/prefscmds.rs", [
    ('p!("uiScaling", "User Interface", "UI Scaling", "Scale", num(0.75, 2.0, "×")),',
     'p!("uiScaling", "User Interface", "UI Scaling", "Scale", num(0.5, 2.0, "×")),'),
])

# --- 4. root: unsafe_code already deny, rust-version 1.95 -----------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
if 'unsafe_code = "deny"' not in root_cargo:
    raise SystemExit('root Cargo.toml: unsafe_code = "deny" not found; check lints')
if 'rust-version = "1.95"' not in root_cargo:
    raise SystemExit('root Cargo.toml: rust-version = "1.95" not found; '
                     "the workflow toolchain pin may no longer suffice")

# --- 5. install the Android crate ----------------------------------------
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit(?:\.git)?", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/vectorcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/vectorcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/clipboard/links. Engine
# bundled-fonts + heif as in both upstream apps.
[package]
name = "vectorcraft-android"
description = "VectorCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "vectorcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
vectorcraft-engine = {{ workspace = true, features = ["bundled-fonts", "heif"] }}
vectorcraft-ui-egui = {{ workspace = true }}
craft = {{ workspace = true, features = ["ui", "keymap", "automation", "platform", "settings", "window"] }}
egui = {{ workspace = true }}
egui_extras = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity"] }}
log = {{ workspace = true }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/vectorcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 VectorCraft patch applied OK")
