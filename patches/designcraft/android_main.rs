//! Android entry for DesignCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/designcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (DesignApp::new + install_framework) without the browser:
//! file dialogs/downloads are unavailable in the pilot (Services default,
//! honest no-ops; SAF bridge is future work).
//!
//! House rules: Simplified Chinese forced (upstream ships a zh interface
//! table in crates/ui-egui/src/i18n.rs, code "zh"), UI scale 50% default
//! (upstream clamp already allows 0.5), landscape + back-confirm + IME
//! blocking live in the Java shell.

use designcraft_engine::Session;
use designcraft_ui_egui::{DesignApp, Services};

struct AndroidShell {
    app: DesignApp,
}

impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.app.logic(ctx);
    }

    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.app.ui(ui);
    }
}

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
            "DesignCraft",
            options,
            Box::new(|cc| {
                let mut app = DesignApp::new(Session::new(), Services::default());
                app.ui.language = "zh".to_string();
                app.ui.ui_scale = 0.5;
                app.install_framework(&cc.egui_ctx);
                Ok(Box::new(AndroidShell { app }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
