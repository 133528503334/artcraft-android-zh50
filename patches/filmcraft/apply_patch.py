#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/filmcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. FilmCraft splits engine/UI (`crates/ui-egui`
library, desktop/web shells construct `FilmcraftApp` directly), so
Android gets a small new crate `apps/filmcraft-android` (our
android_main.rs), mirroring the desktop shell's session wiring minus
desktop services (no file dialogs / cpal audio / control server /
updater / hardware decoders in the pilot; SAF is future work). The
desktop app crate — the only place rfd/arboard/cpal/sys-locale/open/
muda/zbus and eframe wayland/x11 live — is bypassed entirely.

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")` (78 sites).
     The UI crate has no browser APIs (asserted), and the widened
     configuration is the one upstream's web build compiles: no
     craft-update updater, no desktop framework window services
     (`framework::install`/`before_ui`; the entry uses the web shell's
     `install_headless`), frame/scope/waveform jobs pumped
     cooperatively instead of on worker threads, no play-ahead audio
     thread, no media-file refresh watcher, no system-font scan (the
     embedded craft-fonts Hans face is the Chinese fallback, see (4)).
     The engine and codec crates are NOT widened: Android takes their
     native paths (filesystem, autosave journal, pure-Rust
     craft-video/craft-audio codecs), as desktop does.
     Two sites are un-widened back to wasm-only because Android has a
     real filesystem: the crash-log writer (the entry installs a log
     dir in the app-private folder) and the Export Frame default
     folder (home/project folder, not the web's "/exports").
  2. Desktop deps gated away from Android (crates/ui-egui/Cargo.toml):
     eframe `accesskit`/`clipboard` move to a not-android table
     (accesskit is NativeActivity-incompatible — AniCraft lesson;
     egui's accesskit *types* stay, they are unconditional), the
     not-wasm table (craft-update) becomes not-any(wasm, android),
     and the unix rustix table excludes Android (its only use, the
     thread/process CPU clocks in frames.rs, is widened out by (1)).
     Engine features whisper/neural-voices stay off (off by default
     upstream and in the web build), so no candle/ureq stack.
  3. House rules: prefs defaults language zh-cn + ui_scale "50" on
     Android (android_main also forces both after loading saved
     settings); the UI_SCALES choice list, whose floor was 75%, gains
     a "50" entry so the preference validates and shows in Settings.
     Upstream's in-repo `i18n/zh-cn.tsv` catalog (3754 translated
     rows, the fullest catalog) is already compiled in; note the code
     is `zh-cn`, not `zh-hans`.
  4. CJK font is a build input wired in build.sh (CRAFT_FONTS_DIR at
     upstream's pinned craft-fonts rev; crates/text/build.rs embeds
     every face on native targets, Noto Sans CJK SC among them, and
     CRAFT_FONTS_REQUIRED=1 makes a missing face a build error).
     Without it `apply_prefs` would silently fall back to English.
  5. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
     `FilmcraftApp::on_exit` gains the glow-context parameter on
     Android only (the Android crate enables eframe glow as the GLES
     fallback renderer, which changes the trait signature; the
     desktop signature is kept for non-Android builds of the patched
     tree).
  6. Install apps/filmcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity),
     winit pinned to upstream's fork rev. `apps/*` glob picks it up.

Every anchored edit asserts; re-running is idempotent. First-compile
unknowns (craft-* git deps on Android, craft-video/craft-audio codec
crates, wgpu Vulkan / glow GLES on device, cooperative frame pump
performance) are expected CI iteration.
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
        if new in text:
            print(f"already patched {rel}: {old[:60]!r}…")
        elif old in text:
            text = text.replace(old, new, 1)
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

# Un-widen the two sites where Android's real filesystem beats the web
# configuration: crash logs land in the app-private folder, and Export
# Frame defaults beside the project / in the home folder.
edit("crates/ui-egui/src/crash.rs", [
    (f'#[cfg(not({WIDENED}))]\nfn write_log(summary: &str)',
     '#[cfg(not(target_arch = "wasm32"))]\nfn write_log(summary: &str)'),
    (f'#[cfg({WIDENED})]\nfn write_log(_summary: &str) {{}}',
     '#[cfg(target_arch = "wasm32")]\nfn write_log(_summary: &str) {}'),
])
edit("crates/ui-egui/src/panels/frame_export.rs", [
    (f'        if cfg!({WIDENED}) {{\n            return "/exports".into();',
     '        if cfg!(target_arch = "wasm32") {\n            return "/exports".into();'),
])

# --- 2. gate desktop deps -------------------------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ('eframe = { workspace = true, features = ["default_fonts", "wgpu", "accesskit", "clipboard"] }',
     'eframe = { workspace = true, features = ["default_fonts", "wgpu"] }'),
    ("[target.'cfg(unix)'.dependencies]",
     "[target.'cfg(all(unix, not(target_os = \"android\")))'.dependencies]"),
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]\n"
     "craft-update = { workspace = true }",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]\n"
     "craft-update = { workspace = true }"),
    # accesskit/clipboard stay on desktop+web, never on Android.
    ("[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]\n"
     "craft-update = { workspace = true }",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]\n"
     "craft-update = { workspace = true }\n\n"
     "# zh50 Android: no accesskit adapter (NativeActivity-incompatible)\n"
     "# and no arboard clipboard; egui's accesskit types are unconditional.\n"
     "[target.'cfg(not(target_os = \"android\"))'.dependencies]\n"
     'eframe = { workspace = true, features = ["accesskit", "clipboard"] }'),
])

# --- 3. house-rule defaults + scale floor --------------------------------
edit("crates/engine/src/settings/schema.rs", [
    ('pub const UI_SCALES: &[(&str, &str)] = &[\n'
     '    ("auto", "Auto (system)"),\n'
     '    ("75", "75%"),',
     'pub const UI_SCALES: &[(&str, &str)] = &[\n'
     '    ("auto", "Auto (system)"),\n'
     '    ("50", "50%"),\n'
     '    ("75", "75%"),'),
])
edit("crates/engine/src/settings/prefs.rs", [
    ('            interface_language: "system".into(),',
     '            interface_language: if cfg!(target_os = "android") { "zh-cn".into() } else { "system".into() },'),
    ('            ui_scale: "auto".into(),',
     '            ui_scale: if cfg!(target_os = "android") { "50".into() } else { "auto".into() },'),
])

# --- 4. on_exit glow signature (Android) + root unsafe -------------------
on_exit_body = (
    "        self.remember_layout();\n"
    "        // Late screenshot callbacks now find a dropped slot and write nothing; clients get one error.\n"
    "        capture::cancel_all(self);\n"
    "        for viewport in self.ime_viewports.drain(..) {\n"
    "            self.ime_reset.end_viewport(viewport);\n"
    "        }\n"
    "        // Flush the recovery journal and stop the auto-save worker; a session with nothing unsaved\n"
    "        // removes its journal, one with unsaved changes keeps it for the next launch.\n"
    "        self.session.shutdown();\n"
    "        // An update waiting for the exit starts its install helper now.\n"
    "        crate::updates_ui::exiting(self);\n"
    "        // The one path macOS has: its quit ends the process after this, before `run_native`\n"
    "        // returns, so the Nightly session record is finished here (and once, everywhere else).\n"
    "        crate::exit_hook::run_once();\n"
    "    }"
)
edit("crates/ui-egui/src/app.rs", [
    ("    fn on_exit(&mut self) {\n" + on_exit_body,
     "    // zh50 Android: the Android crate enables eframe glow (GLES\n"
     "    // fallback), which adds the glow context to this signature.\n"
     "    #[cfg(target_os = \"android\")]\n"
     "    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {\n"
     + on_exit_body + "\n\n"
     "    #[cfg(not(target_os = \"android\"))]\n"
     "    fn on_exit(&mut self) {\n" + on_exit_body),
])

edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 5. sanity: zh catalog + original icon are where build.sh expects ---
zh = UP / "crates/ui-egui/src/i18n/zh-cn.tsv"
if not zh.is_file():
    raise SystemExit(f"zh-cn catalog missing: {zh}")
rows = [l for l in zh.read_text(encoding="utf-8").splitlines()
        if l and not l.startswith("#")]
print(f"zh-cn catalog: {len(rows)} rows")
icon = UP / "assets/app-icon/hicolor/512x512/apps/ai.storyteller.filmcraft.png"
if not icon.is_file():
    raise SystemExit(f"original upstream icon missing: {icon}")
print(f"original icon: {icon.relative_to(UP)} ({icon.stat().st_size} bytes)")

# --- 6. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit(?:\.git)?", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/filmcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/filmcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/clipboard/links. Engine
# whisper/neural-voices features stay off, as in upstream's web build.
[package]
name = "filmcraft-android"
description = "FilmCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "filmcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
filmcraft-engine = {{ workspace = true }}
filmcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity"] }}
serde_json = {{ workspace = true }}
log = {{ workspace = true }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/filmcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 FilmCraft patch applied OK")
