//! Android entry for SoundCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/soundcraft-android/src/lib.rs`,
//! a cdylib NativeActivity loads. It mirrors the desktop shell's frame
//! plumbing (framework install_headless as on the web, guarded logic,
//! close path) without desktop services: Services::default (no file
//! dialogs in the pilot; SAF is future work), demo session, and no
//! audio player at startup (like upstream `--no-audio`; the app's own
//! audio reopen path may create one on demand — cpal on Android is
//! unverified).
//!
//! House rules: Simplified Chinese forced (upstream zh-Hans catalog is
//! compiled in; the bundled Noto Sans SC subset upstream ships for the
//! web is reused on Android via the wasm-cfg widening in fonts.rs, so
//! Chinese renders without any extra font download), UI scale 50%
//! default (apply_patch widens the 0.75 clamp/slider floor to 0.5),
//! landscape + back-confirm + IME blocking live in the Java shell.

use soundcraft_ui_egui::localization::Language;
use soundcraft_ui_egui::{Services, SoundApp};

struct AndroidShell {
    app: SoundApp,
}

impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.app.guarded(|app| app.logic(ctx));
        if self.app.quit_requested {
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
        self.app.ui.ui_scale = self.app.extra.ui_scale;
        self.app.close_path(ctx);
    }

    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        self.app.raw_input_hook(ctx, raw);
        self.app.before_input(ctx);
    }

    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.app.guarded(|app| app.ui(ui));
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        self.app.close_autosave();
        self.app.player = None;
        self.app.services.run_exit_hook();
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
    // wgpu (Vulkan) first, glow (GLES) as fallback.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let result = eframe::run_native(
            "SoundCraft",
            options,
            Box::new(|cc| {
                soundcraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                let mut app = SoundApp::new(
                    soundcraft_engine::demo::demo_engine(),
                    None,
                    Services::default(),
                );
                // House rules.
                app.ui.language = Language::SimplifiedChinese;
                app.ui.ui_scale = 0.5;
                app.extra.ui_scale = 0.5;
                Ok(Box::new(AndroidShell { app }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
