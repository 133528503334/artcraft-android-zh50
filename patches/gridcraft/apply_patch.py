#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/gridcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. GridCraft splits engine/UI (`crates/ui-egui` library,
browser shell constructs `SheetApp` directly), so Android gets a small
new crate `apps/gridcraft-android` (our android_main.rs).

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`, EXCEPT
     i18n.rs/clock.rs whose native paths (sys-locale, std Instant) are
     exactly right on Android and whose wasm branches use web_sys.
  2. crates/ui-egui/Cargo.toml: drop desktop-only deps (craft-update,
     craft-automation, craft-control) from the not-wasm table; keep
     sys-locale (native language detection, harmless on Android).
  3. Interface scale: INTERFACE_SCALE_MIN 75 -> 50 in crates/ui-egui.
     The default is 100% (user feedback 2026-12-16: forced 50% was too
     small); android_main applies it via a one-time marker-file migration
     that resets only interface_scale on first launch / upgrade, and
     forces language = Zh (upstream ships a zh interface table). The
     widened floor stays so a smaller scale remains a user choice.
  4. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
  5. Install apps/gridcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity),
     winit pinned to upstream's fork rev. `apps/*` glob picks it up.

Every edit asserts its anchor; if upstream moves, this fails loudly.
First-compile unknowns (craft-* git deps on Android, accesskit, CJK
font on device) are expected CI iteration, not hidden.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
SKIP_WIDEN = {"i18n.rs", "clock.rs"}


def edit(rel, pairs):
    p = UP / rel
    text = p.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            raise SystemExit(f"PATCH ANCHOR MISSING in {rel}: {old[:120]!r}")
        text = text.replace(old, new, 1)
    p.write_text(text, encoding="utf-8")
    print(f"patched {rel}")


# --- 1. widen wasm cfgs in the UI crate (minus native-path files) --------
count = 0
for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    if rs.name in SKIP_WIDEN:
        continue
    text = rs.read_text(encoding="utf-8")
    n = text.count('target_arch = "wasm32"')
    if n:
        text = text.replace(
            'target_arch = "wasm32"',
            'any(target_arch = "wasm32", target_os = "android")')
        rs.write_text(text, encoding="utf-8")
        count += n
print(f"widened {count} wasm cfg sites in crates/ui-egui to include android")

for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    if rs.name in SKIP_WIDEN:
        continue
    text = rs.read_text(encoding="utf-8")
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen"):
        if bad in text:
            raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 2. drop desktop deps from the UI crate's not-wasm table -------------
cargo_path = UP / "crates/ui-egui/Cargo.toml"
cargo = cargo_path.read_text(encoding="utf-8")
for line_prefix in ("craft-update = ", "craft-automation = ", "craft-control = "):
    lines = cargo.splitlines(keepends=True)
    kept = [l for l in lines if not l.startswith(line_prefix)]
    if len(kept) == len(lines):
        raise SystemExit(f"PATCH ANCHOR MISSING in crates/ui-egui/Cargo.toml: {line_prefix}")
    cargo = "".join(kept)
cargo_path.write_text(cargo, encoding="utf-8")
print("patched crates/ui-egui/Cargo.toml (desktop deps dropped, sys-locale kept)")

# --- 3. interface scale floor 50 (default 100 via android_main) ----------
edit("crates/ui-egui/src/lib.rs", [
    ("pub const INTERFACE_SCALE_MIN: u16 = 75;",
     "pub const INTERFACE_SCALE_MIN: u16 = 50;"),
])

# --- 4. root: relax unsafe forbid ----------------------------------------
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 5. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/gridcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/gridcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass.
[package]
name = "gridcraft-android"
description = "GridCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "gridcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
gridcraft-engine = {{ workspace = true }}
gridcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity", "persistence"] }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
serde_json = {{ workspace = true }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/gridcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 GridCraft patch applied OK")
