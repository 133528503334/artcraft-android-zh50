//! Android entry for GridCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/gridcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (framework::install_headless + SheetApp::new) without the
//! browser: file dialogs/downloads are unavailable in the pilot (Services
//! default, honest no-ops; SAF bridge is future work).
//!
//! House rules: Simplified Chinese forced (upstream ships a zh interface
//! table, i18n::Language::Zh), UI scale 100% default (user feedback
//! 2026-12-16: the previous forced 50% was too small). One-time migration:
//! the first launch without the marker file below (fresh install or upgrade
//! from the 50% build) resets only `interface_scale` to 100 and writes the
//! marker once the app is actually running; later launches never force the
//! scale again, so a scale the user picks afterwards sticks and all other
//! settings/data are untouched. apply_patch still widens
//! INTERFACE_SCALE_MIN 75 -> 50, so going smaller remains a user choice.
//! Landscape + back-confirm + IME blocking live in the Java shell. CJK
//! glyphs need a font: upstream appends system
//! CJK faces where available; on Android that is unverified — if labels
//! show tofu, embed a Noto Sans SC subset next.

use gridcraft_engine::Session;
use gridcraft_ui_egui::{Services, SheetApp};

/// Marker (in the app's internal data dir) recording that the one-time
/// interface-scale reset to 100% has been applied. Its absence is what
/// triggers the reset, so fresh installs and upgrades from the old forced
/// 50% build take the same path exactly once.
const SCALE_MIGRATION_MARKER: &str = ".gridcraft-interface-scale-100-v1";

struct AndroidShell {
    app: SheetApp,
    /// Set only on the migration launch; written on the first logic pass,
    /// i.e. once the app is running with the reset scale. If the process
    /// dies before that, no marker exists and the next launch retries.
    scale_migration_marker: Option<std::path::PathBuf>,
}

impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        if let Some(marker) = self.scale_migration_marker.take() {
            // Best effort: a failed write just re-applies the same reset
            // (scale only) on the next launch.
            let _ = std::fs::write(marker, b"interface_scale=100\n");
        }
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
    let data_dir = app.internal_data_path();
    if let Some(dir) = &data_dir {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment.
        unsafe {
            std::env::set_var("HOME", dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("TMPDIR", dir);
        }
    }
    // Decide the migration once, before the renderer loop, so a wgpu ->
    // glow retry applies the same reset. With no data dir we cannot record
    // the marker, so apply 100% this launch and retry recording next time
    // rather than leaving an upgraded install stuck at 50%.
    let scale_marker = data_dir
        .as_ref()
        .map(|dir| dir.join(SCALE_MIGRATION_MARKER));
    let reset_interface_scale = scale_marker
        .as_ref()
        .map_or(true, |marker| !marker.exists());
    // wgpu (Vulkan) first, glow (GLES) as fallback, like upstream desktop.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let scale_marker = scale_marker.clone();
        let result = eframe::run_native(
            "GridCraft",
            options,
            Box::new(move |cc| {
                gridcraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                let mut session = Session::new();
                let _ = session.execute("file.new", serde_json::json!({"sample": "sales"}));
                let mut app = SheetApp::new(session, Services::default());
                app.ui.language = gridcraft_ui_egui::i18n::Language::Zh;
                // One-time migration / fresh-install default: reset only
                // the scale, nothing else SheetApp loaded is touched.
                if reset_interface_scale {
                    app.ui.interface_scale = 100;
                }
                SheetApp::setup_context_for_language(
                    &cc.egui_ctx,
                    false,
                    gridcraft_ui_egui::i18n::Language::Zh,
                );
                Ok(Box::new(AndroidShell {
                    app,
                    scale_migration_marker: if reset_interface_scale {
                        scale_marker
                    } else {
                        None
                    },
                }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
