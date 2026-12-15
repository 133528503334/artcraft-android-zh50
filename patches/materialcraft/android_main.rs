//! Android entry for MaterialCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/materialcraft-android/src/lib.rs`,
//! a cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (`materialcraft_engine::new_session()`, then
//! `MaterialCraftApp::new(cc, session, options)`) without the browser:
//! settings live in the app-private folder instead of localStorage, and
//! the SBS library resources are embedded by the native formats build
//! (the browser downloads them beside the wasm). No control server, no
//! native file dialogs or downloads in the pilot (the host's default
//! file service answers picks; a SAF picker is future work).
//! `MaterialCraftApp` itself is the eframe::App, as on desktop and web.
//!
//! House rules: Simplified Chinese forced (our own zh-hans catalog in
//! patches/materialcraft/i18n, installed into the in-repo locales by
//! apply_patch.py and merged with craft-i18n common.tsv at build time;
//! the embedded LXGW WenKai Lite Hans face is registered by the patched
//! appearance::ui_font_stack), UI scale 50% default (patch widens the
//! settings slider floor 0.75 -> 0.5), landscape + back-confirm + IME
//! blocking live in the Java shell.

use materialcraft_ui_egui::{MaterialCraftApp, StartOptions};

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    let mut settings = craft_settings::Location::Memory;
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment.
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("TMPDIR", &dir);
        }
        settings = craft_settings::Location::Dir(dir.join(".config/materialcraft/settings"));
    }
    // wgpu (Vulkan) only for the UI, like upstream desktop/web;
    // eframe's glow feature would change the App::on_exit signature.
    // (The 2D/3D views take the web CPU rendering path in the pilot:
    // no GPU attach, see patches/materialcraft/README.md.)
    let options = eframe::NativeOptions {
        android_app: Some(app),
        renderer: eframe::Renderer::Wgpu,
        ..Default::default()
    };
    let session = materialcraft_engine::new_session();
    let start = StartOptions { frame: None, settings, legacy_settings: None };
    let _ = eframe::run_native(
        "MaterialCraft",
        options,
        Box::new(move |cc| {
            let mut app = MaterialCraftApp::new(cc, session, start);
            // House rules, after saved settings so they win on Android.
            app.ui.prefs.language = "zh-hans".to_string();
            app.ui.prefs.ui_scale = 0.5;
            materialcraft_ui_egui::i18n::set_language("zh-hans");
            Ok(Box::new(app))
        }),
    );
}
