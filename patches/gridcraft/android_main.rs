//! Android entry for GridCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/gridcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (framework::install_headless + SheetApp::new) without the
//! browser: file dialogs/downloads are unavailable in the pilot (Services
//! default, honest no-ops; SAF bridge is future work).
//!
//! House rules: Simplified Chinese forced (upstream ships a zh interface
//! table, i18n::Language::Zh), UI scale 50% default (apply_patch widens
//! INTERFACE_SCALE_MIN 75 -> 50), landscape + back-confirm + IME blocking
//! live in the Java shell. CJK glyphs need a font: upstream appends system
//! CJK faces where available; on Android that is unverified — if labels
//! show tofu, embed a Noto Sans SC subset next.

use gridcraft_engine::Session;
use gridcraft_ui_egui::{Services, SheetApp};

struct AndroidShell {
    app: SheetApp,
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
            "GridCraft",
            options,
            Box::new(|cc| {
                gridcraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                let mut session = Session::new();
                let _ = session.execute("file.new", serde_json::json!({"sample": "sales"}));
                let mut app = SheetApp::new(session, Services::default());
                app.ui.language = gridcraft_ui_egui::i18n::Language::Zh;
                app.ui.interface_scale = 50;
                SheetApp::setup_context_for_language(
                    &cc.egui_ctx,
                    false,
                    gridcraft_ui_egui::i18n::Language::Zh,
                );
                Ok(Box::new(AndroidShell { app }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
