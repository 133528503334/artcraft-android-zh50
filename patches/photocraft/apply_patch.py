#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/photocraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. PhotoCraft splits engine/UI (`crates/ui-egui`
library; desktop and browser shells construct `PhotocraftApp`
directly), so Android gets a small new crate
`apps/photocraft-android` (our android_main.rs), mirroring the
browser shell's construction (`setup_context` + `with_context` over a
fresh `Session`, pro theme, wgpu canvas) with the web-shaped
`Services` backed by the app-private folder. The desktop host wiring
(services::native: monitor profiles, print portal, preset store,
agents/control server, tablet reader, updater) is not reused.

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")` (~500
     sites; the count is printed). The UI crate has no browser APIs
     (asserted), and the widened configuration is the one upstream's
     web build compiles: no craft dialogs/update/agents/trash, no
     control module, no settings store (preferences go through the
     web-shaped load_prefs/save_prefs services instead), file picks
     through `Services::file_dialog`. Fonts stay on the native path:
     the embedded craft-fonts faces (build.sh sets CRAFT_FONTS_DIR;
     crates/text/build.rs embeds them on every non-wasm target) plus
     the on-demand system-font loader draw the Hans interface; the
     served-fonts fetcher is simply never installed. The engine and
     below are NOT widened: Android takes their native paths
     (filesystem, rayon pools, plug-in threads), as desktop does.
  2. crates/ui-egui/Cargo.toml: gate the not-wasm table (craft
     dialogs/update/automation-agents/platform-trash + rayon +
     sys-locale) away from Android, matching the widened code, and
     drop eframe `accesskit` (NativeActivity-incompatible — AniCraft
     lesson). `clipboard` stays (PdfCraft precedent); no
     wayland/x11/links features are enabled. The Android crate's
     eframe `glow` feature (our GLES fallback; upstream is wgpu-only)
     unifies onto ui-egui's eframe and adds the glow context to
     `eframe::App::on_exit`, so both upstream impls in app.rs and
     their forwarding call gain that parameter (first CI run
     49675255422 failed here: E0050 x2 + E0061); android_main.rs
     carries the same signature. craft-tablet is only a
     desktop-app dependency upstream and never enters this build;
     HEIF stays off (opt-in upstream, as in the web default).
  3. House rules: `UiScale` gains a `P50 = "50"` choice below
     upstream's 75% floor (display_scale parses the name, so 50%
     needs no other code; the Preferences choice list and the
     prefs.set validation read the same NAMES table), and the
     Interface defaults become zh-hans + P50 on Android.
     android_main also forces both after saved preferences load.
  4. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var in
     the entry). rust-version is "1.95" at the pinned tag — that is
     the MSRV; the survey's 1.100 is upstream's rust-toolchain.toml
     channel pin, which build.sh overrides with the workflow's
     1.95.0 (asserted here so an upstream MSRV bump fails loudly).
  5. Install apps/photocraft-android/{Cargo.toml,src/lib.rs}:
     cdylib, eframe android-native-activity (matches our
     ShellActivity), wgpu + glow (upstream ships wgpu only; glow is
     our GLES fallback), winit pinned to upstream's fork rev.
     `apps/*` glob picks the crate up.

Chinese catalog + Hans font are build inputs wired in build.sh
(CRAFT_I18N_DIR at upstream's craft-i18n.rev, CRAFT_FONTS_DIR at
upstream's pinned craft-fonts rev; *_REQUIRED=1 makes a missing
catalog/face a build error instead of silently shipping
English/tofu). Every anchored edit asserts; re-running is
idempotent. First-compile unknowns (craft facade features on
Android, engine-core's unix IPP client, sysinfo/parley/
craft-font-catalog native deps, wgpu Vulkan) are expected CI
iteration.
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

# --- 2. gate desktop deps, drop accesskit --------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
])

ui_cargo_path = UP / "crates/ui-egui/Cargo.toml"
ui_cargo = ui_cargo_path.read_text(encoding="utf-8")
# eframe features line: remove accesskit, keep wgpu/clipboard as upstream.
new_ui_cargo, n = re.subn(
    r'(?m)^(eframe = \{ workspace = true, features = \[[^\]]*?)"accesskit", ',
    r"\1",
    ui_cargo,
)
if n == 0:
    if re.search(r'(?m)^eframe = \{ workspace = true, features = \[[^\]]*\] \}', ui_cargo) \
            and '"accesskit"' not in ui_cargo:
        print("already patched crates/ui-egui/Cargo.toml: accesskit absent")
    else:
        raise SystemExit("PATCH ANCHOR MISSING in crates/ui-egui/Cargo.toml: "
                         "eframe accesskit feature")
else:
    ui_cargo_path.write_text(new_ui_cargo, encoding="utf-8")
    print("patched crates/ui-egui/Cargo.toml: eframe accesskit removed")

# --- 2b. on_exit glow signature -------------------------------------------
# Upstream shells are wgpu-only, so upstream's eframe::App::on_exit
# takes no glow context. Our Android crate enables eframe `glow`
# (GLES fallback) and feature unification turns it on for ui-egui's
# eframe too, adding `Option<&glow::Context>` to the trait method.
# Patch both impls in app.rs (PhotocraftApp, Box<PhotocraftApp>) and
# the Box forwarding call; android_main.rs matches. The patched
# tree is only built for Android, where our crate always enables
# glow, so the signature is changed unconditionally (EffectCraft
# precedent) rather than cfg-duplicating the bodies.
app_rs_path = UP / "crates/ui-egui/src/app.rs"
app_rs = app_rs_path.read_text(encoding="utf-8")
ON_EXIT_OLD = "    fn on_exit(&mut self) {"
ON_EXIT_NEW = "    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {"
FORWARD_OLD = "        (**self).on_exit();"
FORWARD_NEW = "        (**self).on_exit(_gl);"
if app_rs.count(ON_EXIT_OLD) == 2 and app_rs.count(FORWARD_OLD) == 1:
    app_rs = app_rs.replace(ON_EXIT_OLD, ON_EXIT_NEW)
    app_rs = app_rs.replace(FORWARD_OLD, FORWARD_NEW)
    app_rs_path.write_text(app_rs, encoding="utf-8")
    print("patched crates/ui-egui/src/app.rs: on_exit glow signature (2 impls)")
elif app_rs.count(ON_EXIT_NEW) == 2 and app_rs.count(FORWARD_NEW) == 1 \
        and ON_EXIT_OLD not in app_rs and FORWARD_OLD not in app_rs:
    print("already patched crates/ui-egui/src/app.rs: on_exit glow signature")
else:
    raise SystemExit(
        "PATCH ANCHOR MISMATCH in crates/ui-egui/src/app.rs: on_exit "
        f"old={app_rs.count(ON_EXIT_OLD)} new={app_rs.count(ON_EXIT_NEW)} "
        f"forward_old={app_rs.count(FORWARD_OLD)} "
        f"forward_new={app_rs.count(FORWARD_NEW)} (expected 2 impls + 1 forward)")
for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    if ON_EXIT_OLD in rs.read_text(encoding="utf-8"):
        raise SystemExit(f"on_exit without glow context left in {rs.relative_to(UP)}")

# --- 3. house-rule defaults + 50% scale choice ----------------------------
edit("crates/engine-core/src/prefs.rs", [
    ('choice!(UiScale { Auto = "auto", P75 = "75",',
     'choice!(UiScale { Auto = "auto", P50 = "50", P75 = "75",'),
    ("            ui_scale: UiScale::Auto,\n            language: \"auto\".into(),",
     "            ui_scale: if cfg!(target_os = \"android\") { UiScale::P100 } else { UiScale::Auto },\n"
     "            language: if cfg!(target_os = \"android\") { \"zh-hans\".into() } else { \"auto\".into() },"),
])

# --- 4. root: unsafe forbid -> deny, rust-version 1.95 --------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
if 'rust-version = "1.95"' not in root_cargo:
    raise SystemExit('root Cargo.toml: rust-version = "1.95" not found; '
                     "the workflow toolchain pin may no longer suffice")
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")

# --- 5. install the Android crate ----------------------------------------
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit(?:\.git)?", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/photocraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/photocraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links, no default_fonts
# (upstream deflates its own bundled faces). HEIF stays off, as in
# upstream's default web build. glow is our GLES fallback; upstream
# shells are wgpu-only.
[package]
name = "photocraft-android"
description = "PhotoCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "photocraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
photocraft-engine = {{ workspace = true }}
photocraft-io = {{ workspace = true }}
photocraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["wgpu", "glow", "clipboard", "android-native-activity"] }}
log = {{ workspace = true }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/photocraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 PhotoCraft patch applied OK")
