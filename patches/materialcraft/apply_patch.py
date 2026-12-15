#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/materialcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. MaterialCraft splits engine/UI (`crates/ui-egui`
library, browser shell constructs `MaterialCraftApp` directly), so
Android gets a small new crate `apps/materialcraft-android` (our
android_main.rs). The workspace member list is explicit upstream, so
the patch adds the crate to it (but not to default-members).

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`, EXCEPT
     theme.rs (native egui default fonts; the wasm branch takes
     craft-ui's deflated copies). The UI crate has no browser APIs
     (asserted: no web_sys/js_sys/wasm_bindgen outside the skipped
     file). Widening gates out agents/autosave/display-loss recovery/
     screen preview/updates_ui/UPDATE_APP and the agent control paths
     on Android, exactly as on the web, and gives Android the web
     file flow (web_files save/export dialogs over the host file
     service) and the cooperative cook/thumbnail paths.
     Surgical reverts after widening, where Android is native:
       - lib.rs: `configure_material_device` and `user_dir` stay
         native (wgpu device + app-private folders exist on Android).
       - material_craft_app.rs: the host file service is neither the
         desktop craft-dialogs panels nor the browser picker on
         Android — the host default answers picks in the pilot (SAF
         later), while thumbnail persistence stays off as on web.
         The 3D/2D GPU attach is NOT reverted: widening also gates
         out the attach_gpu definitions, the gpu state fields and
         the gpu_view/device_display modules (and the frame/viewport
         GPU paths that use them), so reverting only the call site
         does not compile (CI run 49666379564). Android therefore
         takes the web CPU rendering path for the 2D/3D views in
         the pilot; restoring the native GPU view subsystem is a
         separate, larger revert. eframe itself still renders the
         UI through wgpu/Vulkan.
     Engine/eval/formats/nodes/render keep their native paths
     untouched (threads, rayon, fs and embedded SBS library assets
     are all native on Android).
  2. crates/ui-egui/Cargo.toml: the not-wasm table keeps eframe/egui
     default_fonts, craft-atomic, craft-png and sha2 for Android;
     craft-update, craft-dialogs, craft-automation (agents feature),
     craft-control and materialcraft-automation move to a
     not-any(wasm, android) table. The wasm table (craft-platform
     browser feature, wasm-bindgen-futures, web-sys) stays wasm-only.
     eframe accesskit/wayland/x11/links/clipboard are desktop/web-app
     only upstream; the Android crate never enables them (accesskit
     is NativeActivity-incompatible).
  3. Simplified Chinese (ours): upstream has no zh-hans catalog
     anywhere (craft-i18n has no materialcraft.tsv; in-repo locales
     carry only ar). i18n/zh-hans/materialcraft.tsv (1201 rows,
     translated by us; check_i18n.py validates placeholders) is
     installed as crates/ui-egui/locales/zh-hans/materialcraft.tsv,
     where build.rs embeds it beside ar and merges craft-i18n's
     zh-hans/common.tsv when build.sh sets CRAFT_I18N_DIR.
     i18n.rs offers zh-hans (always, on Android: the Hans face below
     is embedded, so the font-coverage filter must not hide it) and
     os_language() returns zh-hans on Android.
  4. CJK font: appearance::ui_font_stack registers an embedded Hans
     face on Android (assets/fonts/zh50-hans.ttf, staged by build.sh
     from the pinned storytold/craft-fonts LXGW WenKai Lite, OFL-1.1
     — the same face the sibling zh50 builds embed), inserted after
     the first face of each family like the Phosphor icon faces.
     build.sh also sets CRAFT_FONTS_DIR/REQUIRED for the craft-ui /
     SBS fallback font inputs.
  5. House-rule defaults in Prefs::default: language zh-hans and
     ui_scale 0.5 on Android; the settings slider floor SCALES
     0.75 -> 0.5. android_main also forces both after construction.
  6. Root Cargo.toml: add the android crate to workspace members;
     unsafe_code forbid -> deny (env::set_var).
  7. Install apps/materialcraft-android/{Cargo.toml,src/lib.rs}:
     cdylib, eframe android-native-activity (matches our
     ShellActivity), winit pinned to upstream's fork rev.

Every anchored edit asserts; if upstream moves, this fails loudly.
First-compile unknowns (craft-* facade crates on Android, wgpu
Vulkan UI rendering, mikktspace/harfrust, cap-std/rustix unix
paths, feature unification pulling accesskit/clipboard) are expected
CI iteration. CI run 49666379564 got through every dependency and
the engine/render crates; materialcraft-ui-egui failed with exactly
3 errors, both patch-made: the GPU attach call site reverted without
its definitions (now left on the web CPU path, above) and the Hans
face wrapped in Arc where Stack::insert takes FontData (the icon
faces unwrap_or_clone first; ours now passes FontData directly).
"""
import pathlib
import re
import shutil
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
WIDENED = 'any(target_arch = "wasm32", target_os = "android")'
SKIP_WIDEN = {
    # Native egui default fonts (default_fonts feature kept for
    # Android); the wasm branch uses craft-ui's deflated copies.
    "crates/ui-egui/src/theme.rs",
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
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen", "browser_files"):
        # browser_files is allowed only inside the surgical host branch
        # reverted below; check it after the reverts instead.
        if bad != "browser_files" and bad in text:
            raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 1b. surgical reverts: Android is native here -------------------------
# lib.rs: wgpu material device + user folders exist on Android.
edit("crates/ui-egui/src/lib.rs", [
    (f'#[cfg(not({WIDENED}))]\npub use materialcraft_render::configure_material_device;',
     '#[cfg(not(target_arch = "wasm32"))]\npub use materialcraft_render::configure_material_device;'),
    (f'#[cfg(not({WIDENED}))]\npub use user_directory::user_dir;',
     '#[cfg(not(target_arch = "wasm32"))]\npub use user_directory::user_dir;'),
])
# user_directory.rs itself: keep the native implementation on Android.
edit("crates/ui-egui/src/user_directory.rs", [
    (f'#[cfg(not({WIDENED}))]\npub fn user_dir',
     '#[cfg(not(target_arch = "wasm32"))]\npub fn user_dir'),
])

# material_craft_app.rs: host files are neither desktop panels nor
# the browser picker on Android. The GPU attach block above it stays
# widened (web CPU view rendering): its attach_gpu definitions, gpu
# fields and gpu_view/device_display modules are gated out by the
# same widening, so a call-site-only revert cannot compile.
edit("crates/ui-egui/src/material_craft_app.rs", [
    (f'''        let host = Self::host_builder().jobs(craft_host::default_jobs());
        #[cfg(not({WIDENED}))]
        let host = {{
            let ctx = cc.egui_ctx.clone();
            let (files, panels) = craft_dialogs::service::FileService::new(craft_host::Wake::new(move || ctx.request_repaint()));
            app.file_panels = Some(panels);
            app.thumbs.enable_persistence(app.ui.prefs.library_cache);
            host.files(Arc::new(files))
        }};''',
     '''        let host = Self::host_builder().jobs(craft_host::default_jobs());
        #[cfg(not(any(target_arch = "wasm32", target_os = "android")))]
        let host = {
            let ctx = cc.egui_ctx.clone();
            let (files, panels) = craft_dialogs::service::FileService::new(craft_host::Wake::new(move || ctx.request_repaint()));
            app.file_panels = Some(panels);
            app.thumbs.enable_persistence(app.ui.prefs.library_cache);
            host.files(Arc::new(files))
        };
        // zh50 Android pilot: no native panels and no browser picker;
        // the host's default file service answers picks until a SAF
        // bridge lands (thumbnail persistence stays off, as on web).'''),
    # The browser picker/download host stays wasm-only.
    (f'''        // The browser host uses the browser's own picker and downloads
        #[cfg({WIDENED})]''',
     '''        // The browser host uses the browser's own picker and downloads
        #[cfg(target_arch = "wasm32")]'''),
])

# No browser file service may remain reachable on Android.
for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    if str(rs.relative_to(UP)) in SKIP_WIDEN:
        continue
    text = rs.read_text(encoding="utf-8")
    if "browser_files" in text and f'#[cfg({WIDENED})]' in text.split("browser_files")[0][-200:]:
        raise SystemExit(f"BROWSER FILE SERVICE WIDENED in {rs.relative_to(UP)}")

# --- 2. gate desktop deps -------------------------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ("""[target.'cfg(not(target_arch = "wasm32"))'.dependencies]
eframe = { workspace = true, features = ["default_fonts"] }
egui = { workspace = true, features = ["default_fonts"] }
craft-atomic = { workspace = true }
craft-png = { workspace = true }
sha2 = { workspace = true }
craft-update = { workspace = true }""",
     """[target.'cfg(not(target_arch = "wasm32"))'.dependencies]
eframe = { workspace = true, features = ["default_fonts"] }
egui = { workspace = true, features = ["default_fonts"] }
craft-atomic = { workspace = true }
craft-png = { workspace = true }
sha2 = { workspace = true }

# zh50 Android: no self-updater, native file panels or agent control
# server, like wasm.
[target.'cfg(not(any(target_arch = "wasm32", target_os = "android")))'.dependencies]
craft-update = { workspace = true }"""),
])

# --- 3. Simplified Chinese catalog + language offering ---------------------
catalog_src = HERE / "i18n/zh-hans/materialcraft.tsv"
catalog_dst = UP / "crates/ui-egui/locales/zh-hans/materialcraft.tsv"
catalog_dst.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(catalog_src, catalog_dst)
print(f"installed {catalog_dst.relative_to(UP)} ({catalog_dst.stat().st_size} bytes)")

edit("crates/ui-egui/src/i18n.rs", [
    ('pub static LANGUAGES: [Language; 2] = [Language { code: "en", name: "English" }, Language { code: "ar", name: "العربية" }];',
     'pub static LANGUAGES: [Language; 3] = [\n'
     '    Language { code: "en", name: "English" },\n'
     '    Language { code: "ar", name: "العربية" },\n'
     '    // zh50: our own catalog (locales/zh-hans/materialcraft.tsv);\n'
     '    // upstream craft-i18n has no MaterialCraft catalog.\n'
     '    Language { code: "zh-hans", name: "简体中文" },\n'
     '];'),
    # The embedded Hans face (appearance::ui_font_stack) is not a face
    # the coverage probe knows, so never hide zh-hans on Android.
    ('        LANGUAGES.iter().enumerate().filter(|(at, language)| *at == 0 || stack.covers_language(language.code, true)).map(|(_, language)| language).collect()',
     '        LANGUAGES\n'
     '            .iter()\n'
     '            .enumerate()\n'
     '            .filter(|(at, language)| {\n'
     '                *at == 0 || stack.covers_language(language.code, true) || (cfg!(target_os = "android") && language.code == "zh-hans")\n'
     '            })\n'
     '            .map(|(_, language)| language)\n'
     '            .collect()'),
    ("""pub fn os_language() -> &'static str {
    I18N.code(I18N.system_lang())
}""",
     """pub fn os_language() -> &'static str {
    // zh50 house rule: Android always starts in Simplified Chinese.
    if cfg!(target_os = "android") {
        return "zh-hans";
    }
    I18N.code(I18N.system_lang())
}"""),
])

# --- 4. embedded Hans face in the UI font stack ---------------------------
edit("crates/ui-egui/src/appearance.rs", [
    ("""    for (name, data) in crate::theme::icon_faces() {
        let data = std::sync::Arc::unwrap_or_clone(data);
        for family in &families {
            stack.insert(family, 1, &name, data.clone());
        }
    }
    stack
}""",
     """    for (name, data) in crate::theme::icon_faces() {
        let data = std::sync::Arc::unwrap_or_clone(data);
        for family in &families {
            stack.insert(family, 1, &name, data.clone());
        }
    }
    // zh50 Android: the embedded Hans face (LXGW WenKai Lite, OFL-1.1,
    // staged by build.sh from pinned storytold/craft-fonts) joins each
    // family right after its first face, so Simplified Chinese never
    // depends on a system font or the craft-ui script faces alone.
    #[cfg(target_os = "android")]
    {
        static ZH50_HANS: &[u8] = include_bytes!("../../../assets/fonts/zh50-hans.ttf");
        // Stack::insert takes FontData, not Arc<FontData> (the icon
        // faces above unwrap_or_clone theirs first).
        let data = egui::FontData::from_static(ZH50_HANS);
        for family in &families {
            stack.insert(family, 1, "zh50-hans", data.clone());
        }
    }
    stack
}"""),
])

# --- 5. house-rule defaults + scale floor ---------------------------------
edit("crates/ui-egui/src/state/prefs.rs", [
    ("            language: crate::i18n::os_language().into(),",
     "            language: if cfg!(target_os = \"android\") {\n"
     "                \"zh-hans\".into()\n"
     "            } else {\n"
     "                crate::i18n::os_language().into()\n"
     "            },"),
    ("            ui_scale: 1.0,",
     "            ui_scale: if cfg!(target_os = \"android\") { 0.5 } else { 1.0 },"),
])
edit("crates/ui-egui/src/preference/general_page.rs", [
    ("const SCALES: std::ops::RangeInclusive<f64> = 0.75..=2.0;",
     "// zh50: the floor is 0.5 so the Android 50% default is reachable\n"
     "// in Settings too (upstream floor was 0.75).\n"
     "const SCALES: std::ops::RangeInclusive<f64> = 0.5..=2.0;"),
])

# --- 6. root: workspace member + relax unsafe forbid ----------------------
edit("Cargo.toml", [
    ('    "apps/materialcraft-web",\n    "xtask",',
     '    "apps/materialcraft-web",\n    "apps/materialcraft-android",\n    "xtask",'),
    ('unsafe_code = "forbid"', 'unsafe_code = "deny"'),
])

# --- 7. install the Android crate -----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/materialcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/materialcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links/clipboard, no glow
# (eframe renders the UI through wgpu/Vulkan; glow would also change
# the App::on_exit signature).
[package]
name = "materialcraft-android"
description = "MaterialCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "materialcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
materialcraft-engine = {{ workspace = true }}
materialcraft-ui-egui = {{ workspace = true }}
craft-settings = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "android-native-activity", "persistence"] }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/materialcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 MaterialCraft patch applied OK")
