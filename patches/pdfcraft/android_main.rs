//! Android entry for PdfCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/pdfcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (settings store, framework runtime install with the
//! interface fonts, `PdfCraftApp::with_host`) without the browser: no
//! file panels/downloads in the pilot (the host's default file service
//! answers Cancelled; SAF bridge is future work).
//!
//! House rules: Simplified Chinese forced (upstream zh-hans catalog from
//! craft-i18n + Hans face from craft-fonts, both embedded at build time
//! by build.sh via CRAFT_I18N_DIR/CRAFT_FONTS_DIR), UI scale 100% default
//! (user device feedback 2026-12-16: the old forced 50% was too small;
//! seeded/migrated once, see below — a scale the user picks afterwards
//! persists), landscape + back-confirm + IME blocking live in the Java
//! shell.

use std::path::PathBuf;
use std::sync::Arc;

use pdfcraft_ui_egui::{AppServices, PdfCraftApp};

/// One-time UI-scale migration marker (prefs-version style), in the
/// app-private data folder. The old build re-forced 50% after loading
/// saved settings on every launch, so an upgraded install may hold a
/// stored 50% the user never chose. While this marker is absent the
/// entry resets ONLY the scale to 100% (all other saved settings are
/// loaded untouched); the marker is written after the app's own
/// save/exit path runs, so a process killed before saving simply
/// re-migrates next launch instead of falling back to the stored 50%.
/// Once the marker exists the saved scale wins, so later user changes
/// persist across launches.
const UI_SCALE_MARKER: &str = "ui-scale-default-100.v1";

struct AndroidShell {
    app: PdfCraftApp,
    // Keeps the file intake open; nothing sends to it in the pilot.
    _intake_sender: craft::platform::open::IntakeSender,
    // Some while the one-time scale migration still needs its marker
    // written (after save/exit); None once migrated or if there is no
    // app-private folder to hold the marker.
    scale_marker: Option<PathBuf>,
}

impl AndroidShell {
    fn write_scale_marker(&self) {
        if let Some(path) = &self.scale_marker {
            let _ = std::fs::write(path, b"1\n");
        }
    }
}

impl eframe::App for AndroidShell {
    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        self.app.raw_input_hook(ctx, raw);
    }

    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        self.app.save(storage);
        // The migrated 100% has now gone through the app's save path;
        // record the migration so later launches keep the saved scale.
        self.write_scale_marker();
    }

    fn on_exit(&mut self, gl: Option<&eframe::glow::Context>) {
        self.app.on_exit(gl);
        self.write_scale_marker();
    }

    fn logic(&mut self, ctx: &egui::Context, frame: &mut eframe::Frame) {
        self.app.logic(ctx, frame);
    }

    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        self.app.ui(ui, frame);
    }
}

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    let mut data_dir: Option<PathBuf> = None;
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment. The settings store resolves its folder from
        // HOME/XDG_CONFIG_HOME (native branch; see apply_patch.py).
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("TMPDIR", &dir);
        }
        data_dir = Some(dir);
    }
    // wgpu (Vulkan) first, glow (GLES) as fallback, like upstream desktop.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let data_dir = data_dir.clone();
        let result = eframe::run_native(
            "PdfCraft",
            options,
            Box::new(move |cc| {
                let settings = pdfcraft_ui_egui::settings::open();
                // Framework runtime with the zh-hans interface fonts (the
                // Hans face is embedded from craft-fonts at build time).
                let lang = pdfcraft_ui_egui::i18n::Lang::from_pref("zh-hans");
                let ctx = cc.egui_ctx.clone();
                let system =
                    craft::ui::runtime::env::SystemReader::start(move || ctx.request_repaint());
                let spec = craft::ui::InstallSpec::new(
                    craft::host::target::ShellInfo::default(),
                    Arc::new(craft::window::system::NoWindows),
                )
                .system(system);
                craft::ui::shell::embed::install(
                    &cc.egui_ctx,
                    spec,
                    &pdfcraft_ui_egui::fonts::ui_fonts(lang),
                )
                .map_err(|error| format!("the runtime could not be installed: {error}"))?;
                let ctx = cc.egui_ctx.clone();
                let wake = craft::host::Wake::new(move || ctx.request_repaint());
                let (intake, sender) = craft::platform::open::FileIntake::new(wake);
                let host = craft::host::Host::builder(pdfcraft_ui_egui::APP_INFO)
                    .i18n(pdfcraft_ui_egui::i18n::host_catalogs())
                    .build();
                let mut app = PdfCraftApp::with_host(
                    Arc::new(host),
                    AppServices::system(&cc.egui_ctx, intake),
                );
                app.apply_settings(&settings.get());
                app.attach_settings(settings);
                // House rules, after saved settings so they win on Android.
                app.language = "zh-hans".to_string();
                // UI scale 100%: seed/migrate once (fresh install, or
                // upgrade from the build that re-forced 50% every
                // launch). Only the scale is reset; every other saved
                // setting above stays. With no app-private folder there
                // is nowhere to keep the marker (or the settings), so
                // seed 100% for the session. Once the marker exists,
                // the saved scale is left alone and user changes stick.
                let scale_marker = data_dir
                    .as_ref()
                    .map(|dir| dir.join(UI_SCALE_MARKER))
                    .filter(|path| !path.exists());
                if scale_marker.is_some() || data_dir.is_none() {
                    app.ui_scale = Some(1.0);
                }
                Ok(Box::new(AndroidShell {
                    app,
                    _intake_sender: sender,
                    scale_marker,
                }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
