//! Android entry for TextureCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/texturecraft-android/src/lib.rs`,
//! a cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (`framework::install_headless`, then
//! `TextureCraftApp::new(cc, session)` around a closed session, like
//! File > Close) without the browser: no control server, no native
//! file dialogs or downloads in the pilot (exports write to the
//! app-private Downloads folder via the patched web_files module; a
//! SAF picker is future work). `TextureCraftApp` itself is the
//! eframe::App, as on desktop and web.
//!
//! House rules: Simplified Chinese forced (upstream zh-Hans catalog
//! from craft-i18n + the Noto Sans CJK SC face from craft-fonts, both
//! embedded at build time by build.sh via
//! CRAFT_I18N_DIR/CRAFT_FONTS_DIR), UI scale 50% default (upstream
//! applied-scale floor is already 0.5), landscape + back-confirm +
//! IME blocking live in the Java shell.

use texturecraft_engine::Session;
use texturecraft_ui_egui::TextureCraftApp;

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment.
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("TMPDIR", &dir);
        }
    }
    // wgpu (Vulkan) first, glow (GLES) as fallback, like upstream desktop.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let result = eframe::run_native(
            "TextureCraft",
            options,
            Box::new(|cc| {
                texturecraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                // No project at start, like the web build.
                let session = Session::closed().map_err(|e| e.to_string())?;
                let mut app = TextureCraftApp::new(cc, session);
                // House rules, after saved settings so they win on Android.
                app.ui.prefs.language = "zh-Hans".to_string();
                app.ui.prefs.ui_scale = 0.5;
                texturecraft_ui_egui::i18n::set_language("zh-Hans");
                Ok(Box::new(app))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
