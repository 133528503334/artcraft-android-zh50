#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/figcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. FigCraft splits engine/UI (`crates/ui-egui`
library, browser shell constructs `FigApp` directly), so Android gets
a small new crate `apps/figcraft-android` (our android_main.rs).

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`, EXCEPT the
     three worker-thread files (canvas/render_worker.rs,
     present/detail.rs, canvas/place_queue.rs): Android has real
     threads, so the native worker path stays. The UI crate has no
     browser APIs (asserted). Widening gates out UPDATE_APP, the
     agents/chat/control_async modules and the desktop design-paste
     path on Android, like the web build. One widened site is then
     reverted: app.rs forces ui_scale 1.0 on wasm (browser zoom);
     Android must use prefs.ui_scale (the 50% house default).
     Lower crates (engine/format/render/text/plugin) keep their
     native paths: their not-wasm deps are pure-Rust codecs, rayon
     and wasmi, all expected to build for Android; collab-net is not
     linked at all (desktop/web app crates only, bypassed).
  2. crates/ui-egui/Cargo.toml: gate the not-wasm table
     (craft-update, figcraft-agent, craft-automation, craft-control,
     craft-ui color_fonts) away from Android, so no rfd/arboard/
     webbrowser/accesskit/x11/wayland enters the graph (those live
     in the desktop app crate, which the wrapper bypasses; the
     Android crate never enables eframe accesskit, which is
     NativeActivity-incompatible).
  3. House rules in crates/engine/src/prefs.rs: UI_SCALE_MIN
     0.75 -> 0.5 and the offered sizes gain 0.5 on Android;
     Prefs::default language zh-Hans + ui_scale 0.5 on Android
     (android_main also forces both on the session).
  4. CJK font: crates/text/build.rs treats Android like wasm for
     the craft-fonts catalog filter (budgeted faces only, not the
     whole manifest the desktop embeds), keeping the native static
     slice; build.sh supplies CRAFT_FONTS_DIR (upstream-pinned
     craft-fonts rev) + CRAFT_FONTS_REQUIRED=1 + FIGCRAFT_EMBED_CJK=1
     so Noto Sans CJK SC is embedded and the required-face check
     binds. fontdb also scans /system/fonts on Android.
  5. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
  6. Install apps/figcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity),
     winit pinned to upstream's fork rev. `apps/*` glob picks it up.

Every anchored edit asserts; if upstream moves, this fails loudly.
First-compile unknowns (craft-ui/host/window runtime on Android,
engine native codec/font-store/ureq paths, wasmi) are expected CI
iteration.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
WIDENED = 'any(target_arch = "wasm32", target_os = "android")'
SKIP_WIDEN = {
    # Native worker threads are right on Android; wasm renders inline.
    "crates/ui-egui/src/canvas/render_worker.rs",
    "crates/ui-egui/src/present/detail.rs",
    "crates/ui-egui/src/canvas/place_queue.rs",
}


def edit(rel, pairs):
    p = UP / rel
    text = p.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            raise SystemExit(f"PATCH ANCHOR MISSING in {rel}: {old[:120]!r}")
        text = text.replace(old, new, 1)
    p.write_text(text, encoding="utf-8")
    print(f"patched {rel}")


# --- 1. widen wasm cfgs in the UI crate ----------------------------------
count = 0
for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    if str(rs.relative_to(UP)) in SKIP_WIDEN:
        continue
    text = rs.read_text(encoding="utf-8")
    n = text.count(WASM)
    if n:
        rs.write_text(text.replace(WASM, WIDENED), encoding="utf-8")
        count += n
print(f"widened {count} wasm cfg sites in crates/ui-egui to include android")

for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    text = rs.read_text(encoding="utf-8")
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen"):
        if bad in text:
            raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# The browser keeps its own zoom (ui_scale forced 1.0); Android must
# follow prefs.ui_scale so the 50% house default actually applies.
edit("crates/ui-egui/src/app.rs", [
    (f"let size = if cfg!({WIDENED}) {{ 1.0 }} else {{ self.session.prefs.ui_scale }};",
     f'let size = if cfg!({WASM}) {{ 1.0 }} else {{ self.session.prefs.ui_scale }};'),
])

# Worker stays native-threaded on Android (render_worker not widened),
# so the wasm-only texture_holds call and browser dropped-file path
# must stay wasm-only; Android uses the native dropped_bytes.
edit("crates/ui-egui/src/canvas.rs", [
    (f"#[cfg({WIDENED})]\n    worker.texture_holds(",
     '#[cfg(target_arch = "wasm32")]\n    worker.texture_holds('),
])
edit("crates/ui-egui/src/open.rs", [
    (f"#[cfg({WIDENED})]\nuse super::services::browser_can_read;",
     '#[cfg(target_arch = "wasm32")]\nuse super::services::browser_can_read;'),
    (f"#[cfg(not({WIDENED}))]\npub(crate) fn dropped_bytes",
     '#[cfg(not(target_arch = "wasm32"))]\npub(crate) fn dropped_bytes'),
    (f"#[cfg({WIDENED})]\npub(crate) fn dropped_bytes",
     '#[cfg(target_arch = "wasm32")]\npub(crate) fn dropped_bytes'),
])

# --- 2. gate desktop deps -------------------------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
])

# --- 3. house-rule defaults + scale floor --------------------------------
edit("crates/engine/src/prefs.rs", [
    ("pub const UI_SCALE_MIN: f64 = 0.75;",
     'pub const UI_SCALE_MIN: f64 = if cfg!(target_os = "android") { 0.5 } else { 0.75 };'),
    ("pub const UI_SCALE_SIZES: [f64; 8] = [0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0];",
     "pub const UI_SCALE_SIZES: [f64; 8] = if cfg!(target_os = \"android\") {\n"
     "    [0.5, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75]\n"
     "} else {\n"
     "    [0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0]\n"
     "};"),
    ('            language: "system".into(),',
     '            language: if cfg!(target_os = "android") { "zh-Hans".into() } else { "system".into() },'),
    ("            ui_scale: 1.0,",
     '            ui_scale: if cfg!(target_os = "android") { 0.5 } else { 1.0 },'),
])

# --- 4. CJK font: budgeted catalog on Android + /system/fonts ------------
edit("crates/text/build.rs", [
    ('    let wasm = std::env::var("CARGO_CFG_TARGET_ARCH").is_ok_and(|a| a == "wasm32");',
     '    let wasm = std::env::var("CARGO_CFG_TARGET_ARCH").is_ok_and(|a| a == "wasm32");\n'
     '    // zh50 Android: the web build\'s budgeted face catalog (plus CJK via\n'
     '    // FIGCRAFT_EMBED_CJK), not the whole manifest desktop embeds; the\n'
     '    // generated slice stays the native static one (catalog_source below).\n'
     '    let android = std::env::var("CARGO_CFG_TARGET_OS").is_ok_and(|a| a == "android");'),
    ("    let entries = match input_fonts(dir.as_deref(), wasm, required, embed_cjk, &embed_scripts, &web_fonts, wasm.then_some(out_dir.as_path())) {",
     "    let entries = match input_fonts(dir.as_deref(), wasm || android, required, embed_cjk, &embed_scripts, &web_fonts, wasm.then_some(out_dir.as_path())) {"),
])
edit("crates/text/src/fontdb.rs", [
    ('    #[cfg(all(unix, not(target_os = "macos")))]\n    {\n        // The standard folders',
     '    #[cfg(target_os = "android")]\n'
     '    {\n'
     '        // zh50 Android: the device\'s own faces (Noto Sans CJK included).\n'
     '        v.push("/system/fonts".into());\n'
     '    }\n'
     '    #[cfg(all(unix, not(target_os = "macos")))]\n'
     '    {\n'
     '        // The standard folders'),
])

# --- 5. root: relax unsafe forbid ----------------------------------------
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 6. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/figcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/figcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links/clipboard.
[package]
name = "figcraft-android"
description = "FigCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "figcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
figcraft-engine = {{ workspace = true }}
figcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity"] }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/figcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 FigCraft patch applied OK")
