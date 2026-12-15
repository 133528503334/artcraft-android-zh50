//! Android entry for DeckCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/deckcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors the web shell's construction
//! (framework `install_headless`, IME pass hooks, sample deck on first
//! run) with the desktop shell's frame plumbing (`logic` + `close_path`,
//! `raw_input_hook` + `before_input`, settings load/save in the
//! app-private folder, AutoRecover) minus desktop services: no file
//! dialogs (SAF is future work; Save As lands in the app-private
//! presentations folder under the suggested name, exports/downloads go
//! to the app-private Downloads folder), no audio device (media plays
//! silently), no updater (ArtCraft Launcher updates the app), no
//! presenter popup window (Presenter View draws in-window, as on web).
//!
//! House rules: Simplified Chinese forced (our catalog in
//! `deckcraft_ui_egui::i18n`, installed by apply_patch.py; the embedded
//! LXGW WenKai Lite Hans face from craft-fonts renders it), UI scale
//! 50% seeded on first launch (upstream floor is already 0.5; a saved
//! ui.json wins afterwards), landscape + back-confirm + IME blocking
//! live in the Java shell.

use std::path::PathBuf;

use deckcraft_engine::Session;
use deckcraft_ui_egui::{Services, SlideApp};

struct AndroidShell {
    app: SlideApp,
    config_dir: Option<PathBuf>,
}

impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.app.logic(ctx);
        self.app.close_path(ctx);
    }

    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        self.app.raw_input_hook(ctx, raw);
        self.app.before_input(ctx);
    }

    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.app.ui(ui);
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        if let Some(hook) = self.app.services.at_exit.take() {
            hook();
        }
        if let Some(dir) = &self.config_dir {
            deckcraft_ui_egui::settings::save(dir, &self.app.ui, &self.app.session.prefs);
        }
        self.app.cleanup_print_previews();
    }
}

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    let mut data_dir: Option<PathBuf> = None;
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment.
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
            "DeckCraft",
            options,
            Box::new(move |cc| {
                deckcraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                deckcraft_ui_egui::install_ime_pass_hooks(&cc.egui_ctx);
                // No picker in the pilot: Save As lands in the app-private
                // presentations folder, downloads/exports in Downloads,
                // both under the suggested name (SAF is future work).
                let services = Services {
                    pick_save: data_dir.as_ref().map(|dir| {
                        let folder = dir.join("presentations");
                        Box::new(move |name: &str| {
                            let _ = std::fs::create_dir_all(&folder);
                            let base = std::path::Path::new(name)
                                .file_name()
                                .map(|n| n.to_string_lossy().into_owned())
                                .unwrap_or_else(|| name.to_string());
                            Some(folder.join(base).to_string_lossy().into_owned())
                        }) as Box<dyn FnMut(&str) -> Option<String>>
                    }),
                    read: Some(Box::new(|p: &str| {
                        std::fs::read(p).map_err(|e| e.to_string())
                    })),
                    write: Some(Box::new(|p: &str, b: &[u8]| {
                        std::fs::write(p, b).map_err(|e| e.to_string())
                    })),
                    download: data_dir.as_ref().map(|dir| {
                        let folder = dir.join("Downloads");
                        Box::new(move |name: &str, bytes: &[u8]| {
                            let base = std::path::Path::new(name)
                                .file_name()
                                .map(|n| n.to_string_lossy().into_owned())
                                .unwrap_or_else(|| name.to_string());
                            if std::fs::create_dir_all(&folder).is_ok() {
                                if let Err(e) = std::fs::write(folder.join(&base), bytes) {
                                    log::error!("download of {base} failed: {e}");
                                }
                            }
                        }) as Box<dyn FnMut(&str, &[u8])>
                    }),
                    ..Default::default()
                };
                let mut app = SlideApp::new(Session::new(), services);
                let config_dir = data_dir.as_ref().map(|d| d.join("deckcraft-config"));
                let mut seeded = false;
                if let Some(dir) = &config_dir {
                    let (ui, prefs) = deckcraft_ui_egui::settings::load(dir);
                    seeded = ui.is_none();
                    if let Some(ui) = ui {
                        app.ui = ui;
                    }
                    if let Some(prefs) = prefs {
                        app.session.prefs = prefs;
                    }
                    // AutoRecover: reopen what a previous run left unsaved.
                    app.session.recovery_dir = Some(dir.join("recovery"));
                    if let Ok(v) = app
                        .session
                        .execute("file.recovery.open", &serde_json::json!({}))
                        && let Some(n) =
                            v.get("opened").and_then(|o| o.as_array()).map(Vec::len)
                        && n > 0
                    {
                        app.set_status(format!("已恢复上次会话的 {n} 个未保存演示文稿"));
                    }
                }
                // House rule: 50% interface seeded on first launch only;
                // a saved ui.json (the user's own setting) wins after that.
                if seeded || config_dir.is_none() {
                    app.ui.ui_scale = 0.5;
                }
                // First run (nothing recovered): the sample deck, as the
                // web shell opens.
                if app.session.documents().is_empty() {
                    if let Err(e) = deckcraft_engine::sample::open_sample(&mut app.session) {
                        log::error!("sample: {e}");
                    }
                }
                Ok(Box::new(AndroidShell { app, config_dir }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
