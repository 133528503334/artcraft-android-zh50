//! Android entry for WordCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/wordcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (settings store, framework runtime install with the
//! interface fonts, `WordApp::new(..).with_host(..).with_settings(..)`)
//! without the browser: no file panels/downloads in the pilot (the
//! host's default file service answers Cancelled; SAF is future work).
//! Opens the upstream sample document so first run has content.
//!
//! House rules: Simplified Chinese forced (upstream zh-hans catalog
//! from craft-i18n + CJK face subset from craft-fonts, both embedded
//! at build time by build.sh via CRAFT_I18N_DIR/CRAFT_FONTS_DIR), UI
//! scale 50% default (upstream InterfaceSize floor is already 50%),
//! landscape + back-confirm + IME blocking live in the Java shell.

use std::sync::Arc;

use wordcraft_engine::Session;
use wordcraft_ui_egui::prefs::Prefs;
use wordcraft_ui_egui::{Services, WordApp};

struct AndroidShell {
    app: WordApp,
    settings: craft::settings::SharedSettings<Prefs>,
    // Keeps the file intake open; nothing sends to it in the pilot.
    _intake_sender: craft::platform::open::IntakeSender,
}

impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.app.logic(ctx);
        self.settings.lock().tick(web_time::Instant::now());
    }

    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        let _ = raw;
        craft::ui::shell::embed::before_input(ctx, |out| self.app.frame_input(out));
    }

    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.app.ui(ui);
    }
}

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    let mut settings_dir = None;
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment.
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("TMPDIR", &dir);
        }
        settings_dir = Some(dir.join("wordcraft-settings"));
    }
    // wgpu (Vulkan) first, glow (GLES) as fallback, like upstream desktop.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let settings_dir = settings_dir.clone();
        let result = eframe::run_native(
            "WordCraft",
            options,
            Box::new(move |cc| {
                let ctx = cc.egui_ctx.clone();
                // Settings on disk in the app-private folder (in memory
                // only if the platform gave us no folder).
                let location = match &settings_dir {
                    Some(dir) => craft::settings::Location::Dir(dir.clone()),
                    None => craft::settings::Location::Memory,
                };
                let (store, _report) = craft::settings::SettingsStore::<Prefs>::open_with(
                    craft::settings::OpenOptions::<Prefs>::new(location),
                );
                let settings = craft::settings::SharedSettings::new(store);
                // House rules, after saved settings so they win on Android.
                settings.lock().update(|prefs| {
                    prefs.language = "zh-hans".to_string();
                    if let Some(size) =
                        wordcraft_ui_egui::theme::InterfaceSize::from_percent(50.0)
                    {
                        prefs.interface_size = size;
                    }
                });
                let lang = wordcraft_ui_egui::i18n::Lang::from_pref("zh-hans");
                let wake_ctx = ctx.clone();
                let spec = craft::ui::InstallSpec::new(
                    craft::host::target::ShellInfo::default(),
                    Arc::new(craft::window::system::NoWindows),
                )
                .app_id("wordcraft")
                .system(craft::platform::appearance::SystemReader::start(move || {
                    wake_ctx.request_repaint()
                }));
                craft::ui::shell::embed::install(
                    &ctx,
                    spec,
                    &wordcraft_ui_egui::ui_fonts(lang),
                )
                .map_err(|error| format!("the runtime could not be installed: {error}"))?;
                let host = Arc::new(
                    craft::host::Host::builder(wordcraft_ui_egui::APP)
                        .i18n(wordcraft_ui_egui::i18n::catalogs())
                        .settings(Arc::new(settings.clone()))
                        .lang(lang.craft_lang())
                        .build(),
                );
                let wake_ctx = ctx.clone();
                let (intake, sender) = craft::platform::open::FileIntake::new(
                    craft::host::Wake::new(move || wake_ctx.request_repaint()),
                );
                let services = Services {
                    print: Some(craft::print::spool::Spool::new(host.jobs_shared().clone())),
                    intake: Some(intake),
                    ..Default::default()
                };
                let session = Session::new(wordcraft_engine::sample::sample_document());
                let app = WordApp::new(session, services)
                    .with_host(host)
                    .with_settings(settings.clone());
                Ok(Box::new(AndroidShell { app, settings, _intake_sender: sender }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
