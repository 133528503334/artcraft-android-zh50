#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/texturecraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. TextureCraft splits engine/UI (`crates/ui-egui`
library, browser shell constructs `TextureCraftApp` directly), so
Android gets a small new crate `apps/texturecraft-android` (our
android_main.rs). The workspace member list is explicit upstream, so
the patch adds the crate to it.

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`, EXCEPT files
     whose native branch is the right Android path or whose wasm branch
     is browser-only:
       - fonts.rs (native Phosphor + egui default fonts; the embedded
         craft-fonts CJK faces are checked first either way, and the
         wasm branch would wait for web_assets' icon font, which
         Android never installs)
       - i18n.rs (os_language patched to zh-Hans on Android instead of
         sys-locale / navigator.language)
       - render_mode.rs (native worker-thread path tracer; only its
         save-to-download branch is widened by hand)
       - histogram_cache{,.rs} (native thread scheduling, not the
         browser idle callback in histogram_schedule.rs)
       - web_files.rs (surgical: the web module's save/export/download
         logic is reused on Android with download() writing to the
         app-private Downloads folder; the browser file picker is a
         logged no-op until SAF lands)
     Two widened sites are then reverted to wasm-only because Android
     has real threads and a monotonic clock: spawn_worker and now_ms
     (eframe::web::now_sec does not exist off wasm). After that no
     browser API may remain in a widened file (asserted). Widening is
     what gates out agents/file_dialogs/updates_ui/autosave and the
     other desktop-only modules on Android, exactly as on the web.
  2. crates/ui-egui/Cargo.toml: the not-wasm table keeps only
     eframe default_fonts / tempfile / raw-window-handle for Android;
     craft-tablet (wayland feature), sys-locale, craft-update,
     craft-dialogs, craft-automation, craft-control and
     texturecraft-automation move to a not-any(wasm, android) table.
     The x11rb/zbus table (screen_pick's X11/Wayland eyedropper) gains
     not(target_os = "android") — Android is unix, so it would
     otherwise leak in — and screen_pick's unix-not-macos cfgs gain
     the same exclusion, joining the macOS fallback. craft-zip (the
     export zip in web_files) is added for Android. eframe accesskit
     is desktop/web-app-only upstream; the Android crate never enables
     it (NativeActivity-incompatible), nor wayland/x11/links/clipboard.
  3. House-rule defaults in Prefs::default: language zh-Hans and
     ui_scale 0.5 on Android (upstream UI_SCALE_APPLIED floor is
     already 0.5; android_main also forces both after construction).
  4. Root Cargo.toml: add the android crate to workspace members;
     unsafe_code forbid -> deny (env::set_var).
  5. Install apps/texturecraft-android/{Cargo.toml,src/lib.rs}:
     cdylib, eframe android-native-activity (matches our
     ShellActivity), winit pinned to upstream's fork rev.

Chinese catalog + CJK font are build inputs wired in build.sh
(CRAFT_I18N_DIR/CRAFT_FONTS_DIR; ui-egui's build.rs embeds the
desktop face set — Noto Sans CJK SC included — on non-wasm targets).
Every anchored edit asserts; if upstream moves, this fails loudly.
First-compile unknowns (craft-* facade crates on Android, sysinfo/
cap-std/dirs in the native engine/formats/render crates, feature
unification pulling accesskit/clipboard) are expected CI iteration.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
WIDENED = 'any(target_arch = "wasm32", target_os = "android")'
SKIP_WIDEN = {
    "crates/ui-egui/src/fonts.rs",
    "crates/ui-egui/src/i18n.rs",
    "crates/ui-egui/src/render_mode.rs",
    "crates/ui-egui/src/histogram_cache.rs",
    "crates/ui-egui/src/histogram_cache/histogram_job.rs",
    "crates/ui-egui/src/histogram_cache/histograms.rs",
    # Browser idle-callback scheduler; its module gate in
    # histogram_cache.rs stays wasm-only, so it never compiles here.
    "crates/ui-egui/src/histogram_cache/histogram_schedule.rs",
    "crates/ui-egui/src/web_files.rs",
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

# Revert the two sites that must stay wasm-only (real threads/clock).
edit("crates/ui-egui/src/lib.rs", [
    (f'#[cfg(not({WIDENED}))]\nfn spawn_worker',
     '#[cfg(not(target_arch = "wasm32"))]\nfn spawn_worker'),
    (f'#[cfg({WIDENED})]\nfn spawn_worker',
     '#[cfg(target_arch = "wasm32")]\nfn spawn_worker'),
    (f'    #[cfg(not({WIDENED}))]\n    {{\n        static START',
     '    #[cfg(not(target_arch = "wasm32"))]\n    {\n        static START'),
    (f'    #[cfg({WIDENED})]\n    {{\n        eframe::web::now_sec()',
     '    #[cfg(target_arch = "wasm32")]\n    {\n        eframe::web::now_sec()'),
])

for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    if str(rs.relative_to(UP)) in SKIP_WIDEN:
        continue
    text = rs.read_text(encoding="utf-8")
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen"):
        if bad in text:
            raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 1b. skipped files: surgical Android branches -------------------------
# i18n: no sys-locale / navigator on Android; the house language is zh-Hans.
edit("crates/ui-egui/src/i18n.rs", [
    ('    #[cfg(not(target_arch = "wasm32"))]\n    let locale = sys_locale::get_locale();',
     '    #[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\n'
     '    let locale = sys_locale::get_locale();\n'
     '    #[cfg(target_os = "android")]\n'
     '    let locale = Some("zh-Hans".to_owned());'),
])

# render_mode: native tracer stays; saving the render uses download().
edit("crates/ui-egui/src/render_mode.rs", [
    ('    #[cfg(not(target_arch = "wasm32"))]\n    {\n        use crate::file_dialogs::{Bound, FileDialog};',
     '    #[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\n'
     '    {\n        use crate::file_dialogs::{Bound, FileDialog};'),
    ('    #[cfg(target_arch = "wasm32")]\n    match crate::web_files::download(&name, &png) {',
     '    #[cfg(any(target_arch = "wasm32", target_os = "android"))]\n'
     '    match crate::web_files::download(&name, &png) {'),
])

# web_files: reuse the web module's byte-based save/export on Android.
edit("crates/ui-egui/src/web_files.rs", [
    ('#[cfg(any(target_arch = "wasm32", test))]\nuse texturecraft_engine::formats::ExportedFile;',
     '#[cfg(any(target_arch = "wasm32", target_os = "android", test))]\n'
     'use texturecraft_engine::formats::ExportedFile;'),
    ('#[cfg_attr(not(target_arch = "wasm32"), allow(dead_code))]',
     '#[cfg_attr(not(any(target_arch = "wasm32", target_os = "android")), allow(dead_code))]'),
    # Native-dialog variants give way to the web module's on Android.
    ('#[cfg(not(target_arch = "wasm32"))]\npub fn import_bake_mesh',
     '#[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\npub fn import_bake_mesh'),
    ('#[cfg(not(target_arch = "wasm32"))]\npub fn import_environment',
     '#[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\npub fn import_environment'),
    # Dropped files: no path queue (import_resources is desktop-only) and
    # no browser byte read on Android; a logged no-op for the pilot.
    ('    #[cfg(not(target_arch = "wasm32"))]\n'
     '    {\n'
     '        let _ = ctx;\n'
     '        dropped_paths(app, std::iter::once(file.path().to_path_buf()));\n'
     '    }\n'
     '    #[cfg(target_arch = "wasm32")]',
     '    #[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\n'
     '    {\n'
     '        let _ = ctx;\n'
     '        dropped_paths(app, std::iter::once(file.path().to_path_buf()));\n'
     '    }\n'
     '    #[cfg(target_os = "android")]\n'
     '    {\n'
     '        let _ = (app, ctx, file);\n'
     '        log::warn!("dropped files are not supported on Android yet");\n'
     '    }\n'
     '    #[cfg(target_arch = "wasm32")]'),
    ('        cfg!(not(target_arch = "wasm32"))',
     '        cfg!(not(any(target_arch = "wasm32", target_os = "android")))'),
    ('    #[cfg(not(target_arch = "wasm32"))]\n    {\n        let paths: Vec<_>',
     '    #[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\n'
     '    {\n        let paths: Vec<_>'),
    ('    #[cfg(target_arch = "wasm32")]\n    for file in allowed_files {',
     '    #[cfg(any(target_arch = "wasm32", target_os = "android"))]\n'
     '    for file in allowed_files {'),
    ('#[cfg(not(target_arch = "wasm32"))]\nfn dropped_paths',
     '#[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\nfn dropped_paths'),
    ('#[cfg(any(target_arch = "wasm32", test))]\nfn zip_files',
     '#[cfg(any(target_arch = "wasm32", target_os = "android", test))]\nfn zip_files'),
    ('#[cfg(any(target_arch = "wasm32", test))]\n'
     'use texturecraft_engine::shader_parameters::shader_parameters_sidecar;',
     '#[cfg(any(target_arch = "wasm32", target_os = "android", test))]\n'
     'use texturecraft_engine::shader_parameters::shader_parameters_sidecar;'),
    ('#[cfg(target_arch = "wasm32")]\npub use web::{',
     '#[cfg(any(target_arch = "wasm32", target_os = "android"))]\npub use web::{'),
    ('#[cfg(target_arch = "wasm32")]\nmod web {',
     '#[cfg(any(target_arch = "wasm32", target_os = "android"))]\nmod web {'),
    ('    use super::*;\n    use serde_json::Value;\n    use wasm_bindgen::JsCast as _;',
     '    use super::*;\n    use serde_json::Value;\n'
     '    #[cfg(target_arch = "wasm32")]\n    use wasm_bindgen::JsCast as _;'),
    # The browser picker (rfd async) has no Android backend yet: SAF later.
    ('    fn pick(ctx: &egui::Context, filter: &\'static str, exts: &\'static [&\'static str], '
     'multiple: bool, kind: Pick) {',
     '    #[cfg(target_os = "android")]\n'
     '    fn pick(_ctx: &egui::Context, filter: &\'static str, _exts: &\'static [&\'static str], '
     '_multiple: bool, _kind: Pick) {\n'
     '        // zh50 pilot: no file picker on Android yet (SAF is future work).\n'
     '        log::warn!("file picking ({filter}) is not available on Android yet");\n'
     '    }\n\n'
     '    #[cfg(target_arch = "wasm32")]\n'
     '    fn pick(ctx: &egui::Context, filter: &\'static str, exts: &\'static [&\'static str], '
     'multiple: bool, kind: Pick) {'),
    # A browser download becomes a write into app-private Downloads.
    ('    pub fn download(name: &str, bytes: &[u8]) -> Result<(), String> {\n'
     '        let js = |e: wasm_bindgen::JsValue| format!("{e:?}");',
     '    #[cfg(target_os = "android")]\n'
     '    pub fn download(name: &str, bytes: &[u8]) -> Result<(), String> {\n'
     '        // zh50 pilot: no SAF/share sheet yet, so exports land in the\n'
     '        // app-private Downloads folder under HOME (set by android_main).\n'
     '        let home = std::env::var_os("HOME").map(std::path::PathBuf::from).ok_or("no HOME")?;\n'
     '        let dir = home.join("Downloads");\n'
     '        std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;\n'
     '        let file = name.rsplit(\'/\').next().unwrap_or(name);\n'
     '        let path = dir.join(file);\n'
     '        std::fs::write(&path, bytes).map_err(|e| e.to_string())?;\n'
     '        log::info!("saved {} ({} bytes)", path.display(), bytes.len());\n'
     '        Ok(())\n'
     '    }\n\n'
     '    #[cfg(target_arch = "wasm32")]\n'
     '    pub fn download(name: &str, bytes: &[u8]) -> Result<(), String> {\n'
     '        let js = |e: wasm_bindgen::JsValue| format!("{e:?}");'),
])

# screen_pick: Android is unix but has no X11/Wayland eyedropper; join
# the macOS fallback (pick stays on the model).
sp_count = 0
for rs in sorted((UP / "crates/ui-egui/src/screen_pick").rglob("*.rs")):
    text = rs.read_text(encoding="utf-8")
    n = text.count('all(unix, not(target_os = "macos"))')
    if n:
        rs.write_text(
            text.replace(
                'all(unix, not(target_os = "macos"))',
                'all(unix, not(target_os = "macos"), not(target_os = "android"))',
            ),
            encoding="utf-8",
        )
        sp_count += n
if not sp_count:
    raise SystemExit("PATCH ANCHOR MISSING: screen_pick unix-not-macos cfgs")
print(f"gated {sp_count} screen_pick unix cfgs off Android")

# --- 2. gate desktop deps -------------------------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ("""[target.'cfg(not(target_arch = "wasm32"))'.dependencies]
# The pen force craft-tablet's adapter hands each frame (`viewport.rs`); the desktop app starts the adapter.
craft-tablet = { workspace = true }
eframe = { workspace = true, features = ["default_fonts"] }
sys-locale = "0.3"
# Help > Check for Updates and the check at start (updates_ui.rs).
craft-update = { workspace = true }
# Native file dialogs (file_dialogs.rs); the browser build has none.
craft-dialogs = { workspace = true }
tempfile = "3"
# Whether the app runs in a real window, where an eyedropper pick may take clicks outside it (screen_pick).
raw-window-handle = "0.6"
# Agents in the open window: the agent link (control server, token, connection file), the launcher's
# switch and the Agents page of Settings (agents.rs); the agent folders and the file tools' code the
# window runs agent requests with. The web build has no control server.
craft-automation = { workspace = true, features = ["ui", "agents"] }
craft-control = { workspace = true, features = ["agents"] }
texturecraft-automation = { workspace = true }""",
     """[target.'cfg(not(target_arch = "wasm32"))'.dependencies]
eframe = { workspace = true, features = ["default_fonts"] }
tempfile = "3"
# Whether the app runs in a real window, where an eyedropper pick may take clicks outside it (screen_pick).
raw-window-handle = "0.6"

# zh50 Android: no pen adapter (wayland), OS locale, self-updater, native
# file dialogs or agent control server, like wasm.
[target.'cfg(not(any(target_arch = "wasm32", target_os = "android")))'.dependencies]
# The pen force craft-tablet's adapter hands each frame (`viewport.rs`); the desktop app starts the adapter.
craft-tablet = { workspace = true }
sys-locale = "0.3"
# Help > Check for Updates and the check at start (updates_ui.rs).
craft-update = { workspace = true }
# Native file dialogs (file_dialogs.rs); the browser build has none.
craft-dialogs = { workspace = true }
# Agents in the open window: the agent link (control server, token, connection file), the launcher's
# switch and the Agents page of Settings (agents.rs); the agent folders and the file tools' code the
# window runs agent requests with. The web build has no control server.
craft-automation = { workspace = true, features = ["ui", "agents"] }
craft-control = { workspace = true, features = ["agents"] }
texturecraft-automation = { workspace = true }"""),
    ("[target.'cfg(all(unix, not(target_os = \"macos\"), not(target_arch = \"wasm32\")))'.dependencies]",
     "[target.'cfg(all(unix, not(target_os = \"macos\"), not(target_os = \"android\"), "
     "not(target_arch = \"wasm32\")))'.dependencies]"),
    # craft-zip packs the export zip in web_files, reused on Android.
    ("# Browser file I/O (web_files.rs): async pickers and Blob downloads.\n"
     "[target.'cfg(target_arch = \"wasm32\")'.dependencies]",
     "# zh50 Android: the export zip packer from the web file I/O module.\n"
     "[target.'cfg(target_os = \"android\")'.dependencies]\n"
     "craft-zip = { workspace = true }\n\n"
     "# Browser file I/O (web_files.rs): async pickers and Blob downloads.\n"
     "[target.'cfg(target_arch = \"wasm32\")'.dependencies]"),
])

# --- 3. house-rule defaults ----------------------------------------------
edit("crates/ui-egui/src/state.rs", [
    ("            ui_scale: 1.0,",
     "            ui_scale: if cfg!(target_os = \"android\") { 0.5 } else { 1.0 },"),
    ("            language: crate::i18n::SYSTEM_LANGUAGE.into(),",
     "            language: if cfg!(target_os = \"android\") {\n"
     "                \"zh-Hans\".into()\n"
     "            } else {\n"
     "                crate::i18n::SYSTEM_LANGUAGE.into()\n"
     "            },"),
])

# --- 4. root: workspace member + relax unsafe forbid ----------------------
edit("Cargo.toml", [
    ('"apps/texturecraft-web", "xtask"]',
     '"apps/texturecraft-web", "apps/texturecraft-android", "xtask"]'),
    ('unsafe_code = "forbid"', 'unsafe_code = "deny"'),
])

# --- 5. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/texturecraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/texturecraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links/clipboard.
[package]
name = "texturecraft-android"
description = "TextureCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "texturecraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
texturecraft-engine = {{ workspace = true }}
texturecraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity", "persistence"] }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/texturecraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 TextureCraft patch applied OK")
