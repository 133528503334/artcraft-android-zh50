//! Android entry for LightCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/lightcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors the desktop/web shells'
//! construction without desktop services: a library in the app-private
//! folder (seeded with upstream's procedural demo photos on first run,
//! like desktop), `Services::default` (no file dialogs in the pilot;
//! SAF is future work), the framework runtime via
//! `try_install_framework`, and the UI state persisted as `ui.json`
//! next to the library (loaded like the web shell loads its stored
//! state, saved on exit). No SAM/denoise features: like the web build,
//! the Android crate enables neither engine feature, so no candle/faer
//! ML stack is compiled.
//!
//! House rules: Simplified Chinese forced (upstream's in-repo
//! `locales/zh-hans.json` catalog is compiled in; the Hans face is
//! Noto Sans CJK SC embedded from the pinned craft-fonts input by
//! build.sh, which upstream's native builds do the same way — the
//! wasm-cfg widening makes the UI install fonts without the desktop
//! OS-font fallback, from the embedded faces), UI scale 50% (upstream
//! has no interface-scale preference, so the entry forces egui zoom
//! 0.5 and re-asserts it each logic pass; nothing upstream resets it),
//! landscape + back-confirm + IME blocking live in the Java shell.

use std::path::PathBuf;

use lightcraft_engine::Session;
use lightcraft_ui_egui::i18n::Locale;
use lightcraft_ui_egui::{LightcraftApp, Services, UiState};

struct AndroidShell {
    app: LightcraftApp,
    /// Where the UI state is saved on exit (`None`: no app-private folder).
    ui_state_path: Option<PathBuf>,
}

impl eframe::App for AndroidShell {
    fn clear_color(&self, _visuals: &egui::Visuals) -> [f32; 4] {
        // Same opaque clear as the desktop shell.
        egui::Color32::from_rgb(12, 12, 12).to_normalized_gamma_f32()
    }

    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        // House rule: interface 50%. Upstream has no scale preference
        // and nothing resets the zoom per frame (only the control
        // channel's ui.zoom command sets it), so re-asserting is cheap.
        if (ctx.zoom_factor() - 0.5).abs() > f32::EPSILON {
            ctx.set_zoom_factor(0.5);
        }
        self.app.drain_ui_completions(ctx);
        self.app.logic(ctx);
    }

    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        self.app.drain_ui_completions(ctx);
        self.app.raw_input_hook(ctx, raw);
    }

    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        self.app.perf.host_frame_ms = frame.info().cpu_usage.map(|s| f64::from(s) * 1000.0);
        self.app.ui(ui);
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        if let Some(path) = &self.ui_state_path
            && let Ok(bytes) = serde_json::to_vec_pretty(&self.app.ui)
        {
            if let Some(parent) = path.parent() {
                let _ = std::fs::create_dir_all(parent);
            }
            let _ = std::fs::write(path, bytes);
        }
        if let Err(e) = self.app.session.close_library() {
            log::error!("saving the library failed: {e}");
        }
        // Bounded wait for background renders, as the desktop shell does.
        self.app.shutdown(std::time::Duration::from_secs(2));
    }
}

/// Load the saved UI state the way the web shell loads its stored one:
/// outdated docking arrangements restart from the default, and a stored
/// state means the first-run tour is already due as What's New.
fn load_ui_state(path: &PathBuf) -> Option<UiState> {
    let bytes = std::fs::read(path).ok()?;
    let mut saved = serde_json::from_slice::<serde_json::Value>(&bytes).ok()?;
    if let Some(fields) = saved.as_object_mut() {
        lightcraft_ui_egui::docking::drop_outdated(fields);
        lightcraft_ui_egui::startup::migrate_legacy_seen_version(fields);
    }
    serde_json::from_value::<UiState>(saved).ok().map(UiState::sanitized)
}

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    let mut data_dir = None;
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment. Upstream resolves its config/cache folders
        // from XDG_CONFIG_HOME/XDG_CACHE_HOME/HOME on non-macOS Unix.
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("XDG_CACHE_HOME", dir.join(".cache"));
            std::env::set_var("TMPDIR", &dir);
        }
        data_dir = Some(dir);
    }
    // House rule: Simplified Chinese, before the UI state is constructed.
    lightcraft_ui_egui::i18n::set_default_language(Locale::ZhHans);
    lightcraft_ui_egui::i18n::set_language(Locale::ZhHans);
    // wgpu (Vulkan) first, glow (GLES) as fallback, like upstream desktop.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let data_dir = data_dir.clone();
        let result = eframe::run_native(
            "LightCraft",
            options,
            Box::new(move |cc| {
                cc.egui_ctx.set_zoom_factor(0.5);
                // The library lives in the app-private folder and is
                // seeded with the demo photos on first creation, as on
                // desktop. A library that fails to open is never
                // silently replaced by a demo session (upstream issue
                // #100): the empty session shows the problem window.
                let (session, problem, ui_state_path) = match &data_dir {
                    Some(dir) => {
                        let library_dir = dir.join("lightcraft-library");
                        let mut session = Session::new().with_fs().with_system_clock();
                        let problem = match session.open_library(&library_dir, true) {
                            Ok(_) => None,
                            Err(e) => Some(
                                lightcraft_ui_egui::panels::library_problem::LibraryProblem::new(
                                    library_dir.to_string_lossy(),
                                    e.to_string(),
                                ),
                            ),
                        };
                        (session, problem, Some(dir.join("ui.json")))
                    }
                    // No app-private folder: demo photos in memory only.
                    None => (Session::with_demo().with_fs().with_system_clock(), None, None),
                };
                let mut app = LightcraftApp::new(session, Services::default());
                app.try_install_framework(&cc.egui_ctx)
                    .map_err(|e| -> Box<dyn std::error::Error + Send + Sync> { e.into() })?;
                if let Some(path) = &ui_state_path
                    && let Some(ui) = load_ui_state(path)
                {
                    app.ui = ui;
                }
                // House rules, after saved state so they win on Android.
                app.ui.language = Locale::ZhHans;
                lightcraft_ui_egui::i18n::set_language(Locale::ZhHans);
                app.library_problem = problem;
                Ok(Box::new(AndroidShell { app, ui_state_path }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
