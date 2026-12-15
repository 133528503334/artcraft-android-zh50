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
//! scale 100% default (user, 2026-12-16: the old forced 50% was too
//! small). The scale is NOT forced per launch any more: a one-time
//! migration (marker file in the settings folder) resets only the
//! stored `interface_size` to 100% on first run of this build, so
//! upgrades carrying a stored 50% move up while every other saved
//! preference is preserved; after that, whatever size the user picks
//! in Preferences persists. Landscape + back-confirm + IME blocking
//! live in the Java shell.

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
                // One-time UI-scale migration (50% -> 100%): older
                // builds forced and stored 50%, so changing the
                // Prefs default alone would leave upgraded installs
                // small. Absent marker = first run of this build:
                // reset only `interface_size`, write the marker, and
                // never touch the scale again, so a size the user
                // picks later persists (including 50%). With no
                // settings folder the store is memory-only anyway,
                // so applying 100% there loses nothing.
                let scale_marker = settings_dir
                    .as_ref()
                    .map(|dir| dir.join(".ui-scale-100-migrated"));
                let migrate_scale = scale_marker
                    .as_ref()
                    .is_none_or(|marker| !marker.exists());
                // House rules, after saved settings so they win on Android.
                settings.lock().update(|prefs| {
                    prefs.language = "zh-hans".to_string();
                    if migrate_scale {
                        if let Some(size) =
                            wordcraft_ui_egui::theme::InterfaceSize::from_percent(100.0)
                        {
                            prefs.interface_size = size;
                        }
                    }
                });
                if migrate_scale {
                    if let (Some(dir), Some(marker)) = (&settings_dir, &scale_marker) {
                        // If this write fails the migration simply
                        // retries next launch.
                        let _ = std::fs::create_dir_all(dir);
                        let _ = std::fs::write(marker, b"interface_size reset to 100%\n");
                    }
                }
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
