#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/soundcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. SoundCraft splits engine/UI (`crates/ui-egui`
library, web shell constructs `SoundApp` directly), so Android gets a
small new crate `apps/soundcraft-android` (our android_main.rs).

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`. The UI crate
     has no browser APIs (asserted), and widening is what makes
     fonts.rs embed upstream's bundled Noto Sans SC subset (shipped
     for the web build) on Android too, so the compiled-in zh-Hans
     catalog renders instead of tofu. It also gates out UPDATE_APP,
     the agents module and framework::before_ui on Android.
  2. crates/ui-egui/Cargo.toml: gate the not-wasm table
     (craft-update/automation/control) away from Android.
     Plugin-host crates (clap-host/vst3-host) are unconditional
     ui-egui deps upstream; their x11rb table is
     cfg(all(unix, not(macos))) which fires on Android, so that table
     gains not(target_os = "android") where present (regex, warned
     if absent — those manifests are outside the survey checkout).
     eframe accesskit is desktop-app-only upstream; the Android
     crate never enables it (NativeActivity-incompatible).
  3. House rules: UiState/ExtraState defaults language zh-Hans +
     ui_scale 0.5 on Android; extra_windows clamp/slider floor
     0.75 -> 0.5 so 50% is actually applied. android_main also sets
     the fields directly.
  4. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
  5. Install apps/soundcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity),
     winit pinned to upstream's fork rev. `apps/*` glob picks it up.

Every anchored edit asserts; if upstream moves, this fails loudly.
First-compile unknowns (plugin hosts vst3/clap/au on Android, cpal
playback, craft-video/audio codecs) are expected CI iteration.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
WIDENED = 'any(target_arch = "wasm32", target_os = "android")'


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
SKIP_WIDEN = {"crates/ui-egui/src/import.rs"}  # native decode thread on Android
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

# --- 2. gate desktop deps -------------------------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
])
# Plugin hosts: keep x11rb (X11 plugin-editor windows) off Android.
for crate in ("clap-host", "vst3-host", "au-host"):
    manifest = UP / f"crates/{crate}/Cargo.toml"
    if not manifest.is_file():
        print(f"WARNING: crates/{crate}/Cargo.toml not found; x11rb gating skipped")
        continue
    text = manifest.read_text(encoding="utf-8")
    new, n = re.subn(
        r"cfg\(all\(unix, not\(target_os = \"macos\"\)\)\)",
        'cfg(all(unix, not(target_os = "macos"), not(target_os = "android")))',
        text,
    )
    if n:
        manifest.write_text(new, encoding="utf-8")
        print(f"patched crates/{crate}/Cargo.toml (x11rb table gated off Android)")
    else:
        print(f"WARNING: no unix-not-macos table in crates/{crate}/Cargo.toml; check x11rb on Android")

# x11rb dep gated above, so the X11 host-window modules must not compile
# on Android either; the upstream other.rs stubs take over.
edit("crates/clap-host/src/ffi.rs", [
    ('#[cfg(all(unix, not(target_os = "macos")))]\n#[path = "ffi/hostwin/x11.rs"]',
     '#[cfg(all(unix, not(target_os = "macos"), not(target_os = "android")))]\n#[path = "ffi/hostwin/x11.rs"]'),
    ('#[cfg(not(any(windows, all(unix, not(target_os = "macos")))))]\n#[path = "ffi/hostwin/other.rs"]',
     '#[cfg(not(any(windows, all(unix, not(target_os = "macos"), not(target_os = "android")))))]\n#[path = "ffi/hostwin/other.rs"]'),
])
edit("crates/vst3-host/src/ffi.rs", [
    ('#[cfg(all(unix, not(target_os = "macos")))]\n#[path = "ffi/window/x11.rs"]',
     '#[cfg(all(unix, not(target_os = "macos"), not(target_os = "android")))]\n#[path = "ffi/window/x11.rs"]'),
    ('#[cfg(not(any(target_os = "macos", windows, unix)))]\n#[path = "ffi/window/other.rs"]',
     '#[cfg(not(any(target_os = "macos", windows, all(unix, not(target_os = "android")))))]\n#[path = "ffi/window/other.rs"]'),
])

# --- 3. house-rule defaults + scale floor --------------------------------
edit("crates/ui-egui/src/lib.rs", [
    ("            language: localization::Language::default(),",
     "            language: if cfg!(target_os = \"android\") {\n"
     "                localization::Language::SimplifiedChinese\n"
     "            } else {\n"
     "                localization::Language::default()\n"
     "            },"),
    ("            ui_scale: 1.0,",
     "            ui_scale: if cfg!(target_os = \"android\") { 0.5 } else { 1.0 },"),
])
edit("crates/ui-egui/src/panels/extra_windows.rs", [
    ("            ui_scale: 1.0,",
     "            ui_scale: if cfg!(target_os = \"android\") { 0.5 } else { 1.0 },"),
    ("app.extra.ui_scale.clamp(0.75, 1.5)",
     "app.extra.ui_scale.clamp(0.5, 1.5)"),
    ("egui::Slider::new(&mut app.extra.ui_scale, 0.75..=1.5)",
     "egui::Slider::new(&mut app.extra.ui_scale, 0.5..=1.5)"),
])

# --- 4. root: relax unsafe forbid ----------------------------------------
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 5. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/soundcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/soundcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links.
[package]
name = "soundcraft-android"
description = "SoundCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "soundcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
soundcraft-engine = {{ workspace = true }}
soundcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity", "persistence"] }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/soundcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 SoundCraft patch applied OK")
