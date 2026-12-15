#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/wordcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. WordCraft splits engine/UI (`crates/ui-egui`
library, browser shell constructs `WordApp` directly), so Android gets
a small new crate `apps/wordcraft-android` (our android_main.rs).

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`, EXCEPT
     local_time.rs (native chrono-clock branch is right on Android;
     wasm asks js_sys::Date) and app/frame.rs (native ctx.open_url;
     wasm opens a browser tab via js_sys). After that no browser API
     may remain outside the skipped files (asserted). This also gates
     out UPDATE_APP and the agents module on Android.
  2. crates/ui-egui/Cargo.toml: the not-wasm table keeps chrono's
     clock for Android but craft dialogs/update (rfd panels, ureq
     self-updater) move to a not-any(wasm, android) table. No rfd/
     arboard in ui-egui itself (desktop app crate only, bypassed).
     eframe accesskit is only in dev-dependencies here, so nothing to
     drop from the shipped graph; the Android crate simply never
     enables it (NativeActivity-incompatible — AniCraft lesson).
  3. House-rule defaults in Prefs::default: language zh-hans and
     interface_size 100% on Android (was 50% until 2026-12-16, when
     the user found it too small; android_main still forces the
     language after loading saved settings, but the scale only via a
     one-time migration marker, so user-chosen sizes persist).
  4. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
  5. Install apps/wordcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity),
     winit pinned to upstream's fork rev. `apps/*` glob picks it up.

Chinese catalog + CJK font are build inputs wired in build.sh
(CRAFT_I18N_DIR/CRAFT_FONTS_DIR; ui-egui's build.rs subsets the CJK
faces to the catalog characters). Every edit asserts its anchor.
First-compile unknowns (craft facade automation/control features on
Android, proofing/font-store native paths) are expected CI iteration.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
WIDENED = 'any(target_arch = "wasm32", target_os = "android")'
SKIP_WIDEN = {
    "crates/ui-egui/src/local_time.rs",
    "crates/ui-egui/src/app/frame.rs",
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
    if str(rs.relative_to(UP)) in SKIP_WIDEN:
        continue
    text = rs.read_text(encoding="utf-8")
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen"):
        if bad in text:
            raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 2. gate craft dialogs/update away from Android ----------------------
edit("crates/ui-egui/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]\n"
     'chrono = { version = "0.4.45", default-features = false, features = ["clock"] }\n'
     "# The native file dialogs (rfd) and the self-updater (ureq, ring) do not build for wasm32.\n"
     'craft = { workspace = true, features = ["dialogs", "update"] }',
     "[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]\n"
     'chrono = { version = "0.4.45", default-features = false, features = ["clock"] }\n\n'
     "# zh50 Android: no rfd panels / self-updater, like wasm.\n"
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]\n"
     "# The native file dialogs (rfd) and the self-updater (ureq, ring) do not build for wasm32.\n"
     'craft = { workspace = true, features = ["dialogs", "update"] }'),
])

# --- 3. house-rule defaults ----------------------------------------------
edit("crates/ui-egui/src/prefs.rs", [
    ("            interface_size: theme::InterfaceSize::default(),",
     "            interface_size: if cfg!(target_os = \"android\") {\n"
     "                theme::InterfaceSize::from_percent(100.0).unwrap_or_default()\n"
     "            } else {\n"
     "                theme::InterfaceSize::default()\n"
     "            },"),
    ("            language: i18n::AUTO.into(),",
     "            language: if cfg!(target_os = \"android\") { \"zh-hans\".into() } else { i18n::AUTO.into() },"),
])

# --- 4. root: relax unsafe forbid ----------------------------------------
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 5. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/wordcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/wordcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links.
[package]
name = "wordcraft-android"
description = "WordCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "wordcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
wordcraft-engine = {{ workspace = true }}
wordcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity", "persistence"] }}
craft = {{ workspace = true, features = ["automation", "platform-appearance", "platform-clipboard", "print", "settings", "ui", "window"] }}
web-time = {{ workspace = true }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/wordcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 WordCraft patch applied OK")
