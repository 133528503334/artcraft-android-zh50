#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/cadcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. CADCraft splits engine/UI (`crates/ui-egui`
library, browser shell constructs `CadApp` directly), so Android gets
a small new crate `apps/cadcraft-android` (our android_main.rs).

What the patch does:
  1. crates/{ui-egui,io}/src/**: widen `target_arch = "wasm32"` cfgs
     to `any(target_arch = "wasm32", target_os = "android")`. Neither
     crate has browser APIs (asserted). In ui-egui this gates out
     UPDATE_APP, the agents/updates modules, the framework desktop
     install/before_ui and the system-font scan (the embedded
     craft-fonts Hans face still loads, see build.sh); in io it gates
     out the craft-print system-printer spooler and the DWG worker
     re-exports. Engine/render/fonts keep their native paths
     (threads, rayon, fs, font dirs are all fine on Android).
  2. Manifests: gate the not-wasm dependency tables away from
     Android to match (ui-egui: craft-update/automation/control;
     io: craft-print). No rfd/arboard in either crate (desktop app
     crate only, bypassed). eframe accesskit/wayland/x11/links/
     clipboard are desktop-app-only upstream; the Android crate
     never enables them (accesskit is NativeActivity-incompatible).
  3. House-rule defaults: UiState language Chinese and UiOptions
     interface_scale 0.5 on Android (upstream INTERFACE_SCALES floor
     is already 0.5; android_main migrates the language to Chinese
     once, marker-guarded, after loading saved settings).
  3b. Hans face: crates/fonts/build.rs also reads craft-fonts'
     opt-in native-only fonts/simplified-chinese-manifest.txt
     (LXGW WenKai Lite Regular, Hans). Without this the build
     embedded no Hans/Hant face at all: the main manifest's only
     Hans/Hant faces are Noto Sans CJK SC/TC, which this build.rs
     bars (BARRED_FAMILIES, upstream AGENTS.md), and step 1 gated
     the system-font scan (theme::cjk_font) out on Android — so
     theme::can_show("zh") was false and CadApp::language() fell
     back to English despite Preference::Chinese. That was the
     device-reported "opens in English" bug; the zh.tsv catalog
     itself was always compiled in. With CRAFT_FONTS_REQUIRED set
     (build.sh), a missing simplified manifest / Hans Regular
     face is now a build error, never a silent English UI.
  4. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
  5. Install apps/cadcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity),
     winit pinned to upstream's fork rev. `apps/*` glob picks it up.

Chinese catalog is in-repo (crates/ui-egui/src/i18n/zh.tsv, ~1.5k
rows, include_str! in i18n.rs plus zh_shared.tsv; CRAFT_I18N_DIR
only verifies the shared row); the Hans glyphs come from the
craft-fonts build input wired in build.sh (CRAFT_FONTS_DIR,
REQUIRED=1) via step 3b — without a Hans face upstream keeps the
interface English (theme::can_show). Every edit
asserts its anchor. First-compile unknowns (craft-* git deps on
Android, craft-dwg in-process bridge, wgpu stencil-less canvas)
are expected CI iteration, not hidden.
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


# --- 1. widen wasm cfgs (UI crate + io printer/DWG-worker gating) --------
count = 0
for crate in ("ui-egui", "io"):
    for rs in sorted((UP / f"crates/{crate}/src").rglob("*.rs")):
        text = rs.read_text(encoding="utf-8")
        n = text.count(WASM)
        if n:
            rs.write_text(text.replace(WASM, WIDENED), encoding="utf-8")
            count += n
print(f"widened {count} wasm cfg sites to include android")

for crate in ("ui-egui", "io"):
    for rs in sorted((UP / f"crates/{crate}/src").rglob("*.rs")):
        text = rs.read_text(encoding="utf-8")
        for bad in ("web_sys::", "js_sys::", "wasm_bindgen"):
            if bad in text:
                raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 2. gate desktop deps in manifests -----------------------------------
for crate in ("ui-egui", "io"):
    edit(f"crates/{crate}/Cargo.toml", [
        ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
         "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
    ])

# --- 3. house-rule defaults ----------------------------------------------
# Autosave is native file I/O (fine on Android); widening gated it out.
edit("crates/ui-egui/src/autosave.rs", [
    (f'#[cfg(not({WIDENED}))]\n    pub fn enable_autosave',
     '#[cfg(not(target_arch = "wasm32"))]\n    pub fn enable_autosave'),
])

edit("crates/ui-egui/src/lib.rs", [
    ("            interface_language: i18n::Preference::default(),",
     "            interface_language: if cfg!(target_os = \"android\") {\n"
     "                i18n::Preference::Chinese\n"
     "            } else {\n"
     "                i18n::Preference::default()\n"
     "            },"),
])
edit("crates/ui-egui/src/options.rs", [
    ("            interface_scale: 1.0,",
     "            interface_scale: if cfg!(target_os = \"android\") { 0.5 } else { 1.0 },"),
])

# --- 3b. embed the Hans face (simplified-Chinese manifest) ----------------
# Root cause of "opens in English": fonts/build.rs read only
# fonts/manifest.txt, whose Hans/Hant faces (Noto Sans CJK SC/TC) it
# bars, and step 1 gated theme::cjk_font's system scan out on Android,
# so can_show("zh") was false. Read the opt-in native-only simplified
# manifest too (same eight-field format; LXGW WenKai Lite Regular,
# Hans — the route deckcraft/pdfcraft upstream take), never on wasm.
# Optional unless CRAFT_FONTS_REQUIRED (build.sh sets it), in which
# case a missing manifest or Hans Regular face fails the build.
edit("crates/fonts/build.rs", [
    ('    let text = read_manifest(&resolve_font(&root, "fonts/manifest.txt")?)?;\n'
     '    let wasm = std::env::var("CARGO_CFG_TARGET_ARCH").is_ok_and(|a| a == "wasm32");',
     '    let mut text = read_manifest(&resolve_font(&root, "fonts/manifest.txt")?)?;\n'
     '    let wasm = std::env::var("CARGO_CFG_TARGET_ARCH").is_ok_and(|a| a == "wasm32");\n'
     '    // zh50 Android: the main manifest\'s Hans/Hant faces are barred\n'
     '    // below and Android has no system-font scan in this build, so\n'
     '    // also embed the native-only Simplified Chinese face (LXGW\n'
     '    // WenKai Lite, Hans); without it can_show("zh") is false and\n'
     '    // the interface stays English. Never on wasm.\n'
     '    let required = std::env::var_os("CRAFT_FONTS_REQUIRED").is_some();\n'
     '    if !wasm {\n'
     '        let zh_manifest = dir.join("fonts/simplified-chinese-manifest.txt");\n'
     '        if required || zh_manifest.is_file() {\n'
     '            rerun_if_changed(&zh_manifest)?;\n'
     '            text.push(\'\\n\');\n'
     '            text.push_str(&read_manifest(&resolve_font(\n'
     '                &root,\n'
     '                "fonts/simplified-chinese-manifest.txt",\n'
     '            )?)?);\n'
     '        }\n'
     '    }'),
    ("    let mut out = String::new();",
     "    let mut out = String::new();\n"
     "    let mut hans_regular = false;"),
    ("        let scripts: Vec<String> = scripts.split(',').map(|s| format!(\"{:?}\", s.trim())).collect();",
     "        if *style == \"Regular\" && has(\"Hans\") {\n"
     "            hans_regular = true;\n"
     "        }\n"
     "        let scripts: Vec<String> = scripts.split(',').map(|s| format!(\"{:?}\", s.trim())).collect();"),
    ("    Ok(out)\n}",
     "    if required && !wasm && !hans_regular {\n"
     "        return Err(\"CRAFT_FONTS_REQUIRED is set but no Hans Regular face was embedded \"\n"
     "            .to_string()\n"
     "            + \"(fonts/simplified-chinese-manifest.txt); the Chinese interface would stay English\");\n"
     "    }\n"
     "    Ok(out)\n}"),
])

# --- 4. root: relax unsafe forbid ----------------------------------------
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 5. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/cadcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/cadcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links/clipboard.
[package]
name = "cadcraft-android"
description = "CADCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "cadcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
cadcraft-engine = {{ workspace = true }}
cadcraft-ui-egui = {{ workspace = true }}
cadcraft-io = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity", "persistence"] }}
log = {{ workspace = true }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/cadcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 CADCraft patch applied OK")
