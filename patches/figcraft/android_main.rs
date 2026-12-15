//! Android entry for FigCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/figcraft-android/src/lib.rs`,
//! a cdylib NativeActivity loads. It mirrors the browser shell's
//! construction (framework `install_headless`, guarded background
//! tick, close path, control-input drain) without the browser: the
//! Services trait's defaults answer every dialog/clipboard/URL call
//! with nothing (no file picker in the pilot; SAF is future work),
//! and the session starts with one new document, as the web build
//! does outside host mode. No collab-net link is installed, so live
//! sessions/publishing stay off in the pilot.
//!
//! House rules: Simplified Chinese forced (upstream
//! `locales/zh-Hans.toml` catalog, 94.2% draft, baked into ui-egui;
//! Noto Sans CJK SC embedded from craft-fonts at build time via
//! FIGCRAFT_EMBED_CJK, plus the device's /system/fonts scan), UI
//! scale 50% default (apply_patch lowers the 0.75 floor to 0.5 and
//! keeps Android on prefs.ui_scale instead of the browser's forced
//! 1.0), landscape + back-confirm + IME blocking live in the Java
//! shell.

use figcraft_engine::Session;
use figcraft_ui_egui::{FigApp, Services};

/// Pilot services: trait defaults (no dialogs/downloads/clipboard),
/// with the system language pinned so even a "system" preference
/// resolves to Simplified Chinese.
struct AndroidServices;

impl Services for AndroidServices {
    fn system_language(&self) -> Option<String> {
        Some("zh-Hans".to_string())
    }
}

struct AndroidShell {
    fig: FigApp,
}

impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        // Guarded background work (autosave/live/control deadlines),
        // as both upstream shells run it, then the close path last.
        figcraft_ui_egui::windows::guard(&mut self.fig, ctx, |fig| fig.background_tick(ctx));
        self.fig.close_path(ctx);
    }

    fn raw_input_hook(&mut self, ctx: &egui::Context, raw_input: &mut egui::RawInput) {
        // Control-channel input batch for the frame about to draw,
        // as on desktop/web; before_input gives the runtime its
        // root values (theme, interface scale, direction).
        self.fig.before_input(ctx);
        let events = figcraft_ui_egui::windows::take_input(&mut self.fig, raw_input.viewport_id);
        raw_input.events.extend(events);
    }

    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        let ctx = ui.ctx().clone();
        figcraft_ui_egui::windows::guard(&mut self.fig, &ctx, |fig| fig.ui(ui));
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
            "FigCraft",
            options,
            Box::new(|cc| {
                // No native window system of our own: the headless
                // install the browser shell and tests use.
                figcraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                let mut session = Session::new();
                // House rules, on the session so they win over any
                // restored/default preference.
                session.prefs.language = "zh-Hans".to_string();
                session.prefs.ui_scale = 0.5;
                let fig = FigApp::new(session, Box::new(AndroidServices));
                Ok(Box::new(AndroidShell { fig }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
