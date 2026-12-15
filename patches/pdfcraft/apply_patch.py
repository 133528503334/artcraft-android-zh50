#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/pdfcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. PdfCraft splits engine/UI (`crates/ui-egui` library,
browser shell constructs `PdfCraftApp::with_host`), so Android gets a
small new crate `apps/pdfcraft-android` (our android_main.rs).

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`, EXCEPT files
     whose native branch is the right Android path or whose wasm branch
     is browser-only:
       - i18n.rs (native env-locale detection; wasm uses navigator)
       - app/settings.rs (native on-disk store under HOME/XDG; wasm
         uses browser localStorage)
       - workflows.rs + workflows/ocr_web.rs (Web Worker OCR, wasm-only
         module) and workflows/web_print.rs (browser print iframe;
         its planning code already compiles natively)
     Two widened sites are then reverted to wasm-only: the ocr_route/
     ocr_web re-exports in lib.rs and the page-title web_sys block in
     app.rs. After that no browser API may remain outside the skipped
     files (asserted).
  2. crates/{sign,optimize}/src/**: same widening, so their
     desktop-only native code (aws-lc-rs RSA, external tesseract
     process, thread-priority) stays off Android and the portable
     paths upstream maintains for wasm are used instead.
  3. Manifests: gate the not-wasm dependency tables away from Android
     to match (ui-egui: craft update/dialogs/automation-agents/
     control-agents, arboard, getrandom; ocr: craft-image-codecs;
     optimize: thread-priority; sign: aws-lc-rs, keeping getrandom
     for Android). ui-egui's unconditional rfd moves into the gated
     table (no direct rfd use in ui-egui; the dialogs service that
     needs it is gated out). eframe accesskit+links drop from
     ui-egui (accesskit compile-errors with NativeActivity — AniCraft
     lesson; links pulls webbrowser, no browser to open on Android).
  4. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
  5. Install apps/pdfcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity),
     winit pinned to upstream's fork rev. `apps/*` glob picks it up.
  6. House rules in android_main: zh-hans forced, ui_scale 100%
     seeded/migrated once via a marker file in the app-private folder
     (user device feedback 2026-12-16: the old every-launch forced
     50% was too small; after migration the saved scale wins, so user
     changes persist). Chinese catalog + Hans font are build inputs
     wired in build.sh (CRAFT_I18N_DIR/CRAFT_FONTS_DIR).

Every edit asserts its anchor; if upstream moves, this fails loudly.
First-compile unknowns (craft-* git deps on Android, rfd/arboard
feature unification, OCR/print/sign portable paths) are expected CI
iteration, not hidden.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
WIDENED = 'any(target_arch = "wasm32", target_os = "android")'
SKIP_WIDEN = {
    "crates/ui-egui/src/i18n.rs",
    "crates/ui-egui/src/app/settings.rs",
    "crates/ui-egui/src/workflows.rs",
    "crates/ui-egui/src/workflows/ocr_web.rs",
    # ocr_ui widened would call ocr_web (wasm-only module) on Android;
    # skipping keeps Android on the native OCR path like desktop.
    "crates/ui-egui/src/workflows/ocr_ui.rs",
    # ocr_verify's model-download wait also calls ocr_web; native path.
    "crates/ui-egui/src/workflows/ocr_verify.rs",
    # print_ui widened would call web_print browser fns; native spooler path.
    "crates/ui-egui/src/workflows/print_ui.rs",
    # print_ui/dialog.rs is print_ui's submodule: widening gated out its
    # native show_chosen_printer/list_printers calls while the native
    # print_ui.rs caller stayed (CI E0599). Keep it native too.
    "crates/ui-egui/src/workflows/print_ui/dialog.rs",
    # fill_sign recover fn is native; settings.rs caller is native too.
    "crates/ui-egui/src/tools/fill_sign.rs",
    "crates/ui-egui/src/workflows/web_print.rs",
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


# --- 1+2. widen wasm cfgs (UI crate minus browser/native-path files,
#          plus the sign/optimize portable-path crates; ocr stays native
#          because crates/engine references it unconditionally) --------
count = 0
for crate in ("ui-egui", "sign", "optimize"):
    for rs in sorted((UP / f"crates/{crate}/src").rglob("*.rs")):
        if str(rs.relative_to(UP)) in SKIP_WIDEN:
            continue
        text = rs.read_text(encoding="utf-8")
        n = text.count(WASM)
        if n:
            rs.write_text(text.replace(WASM, WIDENED), encoding="utf-8")
            count += n
print(f"widened {count} wasm cfg sites to include android")

# Revert the two sites that must stay wasm-only.
edit("crates/ui-egui/src/lib.rs", [
    (f'#[cfg({WIDENED})]\nuse workflows::ocr_route;',
     '#[cfg(target_arch = "wasm32")]\nuse workflows::ocr_route;'),
    (f'#[cfg({WIDENED})]\nuse workflows::ocr_web;',
     '#[cfg(target_arch = "wasm32")]\nuse workflows::ocr_web;'),
])
edit("crates/ui-egui/src/app.rs", [
    (f'#[cfg({WIDENED})]\n            if let Some(document) = web_sys::window()',
     '#[cfg(target_arch = "wasm32")]\n            if let Some(document) = web_sys::window()'),
    # ocr_web fields stay wasm-only (module is wasm-only; ocr_ui skipped).
    (f'#[cfg({WIDENED})]\n            ocr_web_batch: None,',
     '#[cfg(target_arch = "wasm32")]\n            ocr_web_batch: None,'),
    (f'#[cfg({WIDENED})]\n            ocr_web_waiting: None,',
     '#[cfg(target_arch = "wasm32")]\n            ocr_web_waiting: None,'),
    (f'#[cfg({WIDENED})]\n        craft::quit::web::hold_leave(self.work_at_risk());',
     '#[cfg(target_arch = "wasm32")]\n        craft::quit::web::hold_leave(self.work_at_risk());'),
    (f'#[cfg({WIDENED})]\n        if self.ocr_verify.awaiting_models.is_some() {{',
     '#[cfg(target_arch = "wasm32")]\n        if self.ocr_verify.awaiting_models.is_some() {'),
])
edit("crates/ui-egui/src/lib.rs", [
    (f'#[cfg({WIDENED})]\n    ocr_web_batch: Option<ocr_web::Batch>,',
     '#[cfg(target_arch = "wasm32")]\n    ocr_web_batch: Option<ocr_web::Batch>,'),
    (f'#[cfg({WIDENED})]\n    ocr_web_waiting: Option<ocr_ui::WaitingFiles>,',
     '#[cfg(target_arch = "wasm32")]\n    ocr_web_waiting: Option<ocr_ui::WaitingFiles>,'),
])

# Browser-only APIs must not survive outside the skipped files.
for crate in ("ui-egui", "sign", "optimize"):
    for rs in sorted((UP / f"crates/{crate}/src").rglob("*.rs")):
        if str(rs.relative_to(UP)) in SKIP_WIDEN:
            continue
        text = rs.read_text(encoding="utf-8")
        for bad in ("web_sys::", "js_sys::", "wasm_bindgen"):
            # app.rs keeps one wasm-gated web_sys block (reverted above).
            if bad in text and not (rs.name == "app.rs" and bad == "web_sys::"):
                raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 3. gate desktop deps in manifests -----------------------------------
edit("crates/ui-egui/Cargo.toml", [
    # accesskit (NativeActivity-incompatible) + links (webbrowser) out.
    ('eframe = { workspace = true, features = ["default_fonts", "wgpu", "glow", "accesskit", "persistence", "links", "clipboard"] }',
     'eframe = { workspace = true, features = ["default_fonts", "wgpu", "glow", "persistence", "clipboard"] }'),
    # rfd is only used through the gated dialogs service; move it there.
    ("rfd = { workspace = true }\ncraft-image-codecs",
     "craft-image-codecs"),
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]\n"
     "rfd = { workspace = true }"),
])
for crate in ("optimize",):
    edit(f"crates/{crate}/Cargo.toml", [
        ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
         "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
    ])
edit("crates/sign/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]\n"
     'aws-lc-rs = { version = "1.18", default-features = false, features = ["aws-lc-sys", "prebuilt-nasm"] }\n'
     'getrandom = "0.4"',
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]\n"
     'aws-lc-rs = { version = "1.18", default-features = false, features = ["aws-lc-sys", "prebuilt-nasm"] }\n'
     'getrandom = "0.4"\n\n'
     "# zh50 Android: getrandom without aws-lc-rs (portable RSA path).\n"
     "[target.'cfg(target_os = \"android\")'.dependencies]\n"
     'getrandom = "0.4"'),
])

# --- 4. root: relax unsafe forbid ----------------------------------------
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 5. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/pdfcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/pdfcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass.
[package]
name = "pdfcraft-android"
description = "PdfCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "pdfcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
pdfcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity", "persistence"] }}
craft = {{ workspace = true, features = ["automation", "ui", "window"] }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/pdfcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 PdfCraft patch applied OK")
