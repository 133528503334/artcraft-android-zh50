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
//! by build.sh via CRAFT_I18N_DIR/CRAFT_FONTS_DIR), UI scale 50% default
//! (upstream `ui_scale::MIN` is already 0.5), landscape + back-confirm +
//! IME blocking live in the Java shell.

use std::sync::Arc;

use pdfcraft_ui_egui::{AppServices, PdfCraftApp};

struct AndroidShell {
    app: PdfCraftApp,
    // Keeps the file intake open; nothing sends to it in the pilot.
    _intake_sender: craft::platform::open::IntakeSender,
}

impl eframe::App for AndroidShell {
    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        self.app.raw_input_hook(ctx, raw);
    }

    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        self.app.save(storage);
    }

    fn on_exit(&mut self, gl: Option<&eframe::glow::Context>) {
        self.app.on_exit(gl);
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
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment. The settings store resolves its folder from
        // HOME/XDG_CONFIG_HOME (native branch; see apply_patch.py).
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
            "PdfCraft",
            options,
            Box::new(|cc| {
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
                app.ui_scale = Some(0.5);
                Ok(Box::new(AndroidShell { app, _intake_sender: sender }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
