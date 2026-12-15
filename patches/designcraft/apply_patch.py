#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/designcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. Unlike AniCraft (binary crate), DesignCraft already
splits engine/UI: `crates/ui-egui` is a library and the browser shell
constructs `DesignApp` directly, so Android gets a small new crate
`apps/designcraft-android` (our android_main.rs) instead of patching the
desktop entry.

What the patch does:
  1. crates/ui-egui/src/**: widen upstream's `target_arch = "wasm32"` cfgs
     to `any(target_arch = "wasm32", target_os = "android")`. Upstream
     maintains that subset as "no desktop services"; Android joins it.
  2. crates/ui-egui/Cargo.toml: gate the desktop-only dependency table
     (craft-update/dialogs/automation/control, raw-window-handle) away
     from Android to match (1).
  3. Root Cargo.toml: unsafe_code forbid -> deny (android_main needs
     env::set_var, unsafe in edition 2024; scoped allow there).
  4. Install apps/designcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (NativeActivity matches our Java
     ShellActivity subclass; GameActivity would not), winit pinned to
     upstream's fork rev. Workspace members glob `apps/*` picks it up.
  5. House rules in android_main: zh forced (upstream zh table exists),
     ui_scale 0.5 default (upstream clamp already allows 0.5).

Every edit asserts its anchor; if upstream moves, this fails loudly.
First-compile unknowns (craft-* git deps on Android, accesskit feature,
CJK font) are expected CI iteration, not hidden.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent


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
    text = rs.read_text(encoding="utf-8")
    n = text.count('target_arch = "wasm32"')
    if n:
        text = text.replace(
            'target_arch = "wasm32"',
            'any(target_arch = "wasm32", target_os = "android")')
        rs.write_text(text, encoding="utf-8")
        count += n
print(f"widened {count} wasm cfg sites in crates/ui-egui to include android")

# browser-only APIs must not survive the widening
for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    text = rs.read_text(encoding="utf-8")
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen"):
        if bad in text:
            raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 2. gate desktop deps in the UI crate --------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
])

# --- 3. root: relax unsafe forbid ----------------------------------------
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 4. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/designcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/designcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass.
[package]
name = "designcraft-android"
description = "DesignCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "designcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
designcraft-engine = {{ workspace = true }}
designcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity", "persistence"] }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
serde_json = {{ workspace = true }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/designcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 DesignCraft patch applied OK")
