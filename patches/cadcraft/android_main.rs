//! Android entry for CADCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/cadcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (framework `install_headless`, `CadApp::new`, profile/
//! prefs restore, GPU canvas when wgpu is up) with the desktop shell's
//! frame plumbing (guarded logic/ui, close path, autosave) and the
//! engine I/O hooks both shells install — minus the browser download
//! delivery, the system-printer spooler and the DWG child-process
//! worker (a cdylib cannot re-exec itself; `allow_in_process` runs the
//! DWG bridge in-process like upstream's Apple-events path). No file
//! picker in the pilot: Save As writes into the app-private drawings
//! folder under the suggested name; Open needs the SAF bridge (future
//! work), drawings otherwise start blank (`Session::new`).
//!
//! House rules: Simplified Chinese by default (in-repo zh catalog;
//! the Hans face — LXGW WenKai Lite from craft-fonts'
//! simplified-chinese-manifest, see apply_patch.py step 3b — is
//! embedded at build time by build.sh via CRAFT_FONTS_DIR; without a
//! Hans face upstream `theme::can_show` falls back to English, which
//! was the device-reported bug). The language is migrated to Chinese
//! once (fresh install, or an upgrade whose stored prefs pin English
//! from the pre-fix build) under a storage marker; after that the
//! user's own language choice is respected. UI scale 50% default
//! (upstream `INTERFACE_SCALES` floor is already 0.5), landscape +
//! back-confirm + IME blocking live in the Java shell.

use std::path::PathBuf;

use cadcraft_engine::Session;
use cadcraft_ui_egui::{CadApp, Services};

/// Storage marker for the one-time zh50 language migration: absent on
/// fresh installs and on upgrades from builds that opened in English
/// (their stored prefs may pin English), present once this build has
/// defaulted the interface language to Chinese. Written in `save()`
/// after the migration decision, so later language changes stick.
const LANGUAGE_MIGRATION_KEY: &str = "cadcraft.zh50.language-default-zh.v1";

struct AndroidShell {
    app: CadApp,
}

impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.app.guarded_logic(ctx);
        if std::mem::take(&mut self.app.quit_requested) {
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
        self.app.close_path(ctx);
    }

    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        self.app.raw_input_hook(ctx, raw);
        self.app.before_input(ctx);
    }

    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.app.guarded_ui(ui);
    }

    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        storage.set_string(cadcraft_ui_egui::options::PROFILE_KEY, self.app.profile_json());
        storage.set_string(cadcraft_ui_egui::PREFS_KEY, self.app.prefs_json());
        storage.set_string(
            cadcraft_ui_egui::autosave::PREFS_KEY,
            cadcraft_ui_egui::autosave::prefs_json(),
        );
        // The creation closure already made the one-time language
        // decision; persisting the marker here (with the prefs above,
        // which now carry the migrated language) means the user's
        // later language choice is never re-forced.
        storage.set_string(LANGUAGE_MIGRATION_KEY, "1".to_string());
    }

    fn persist_egui_memory(&self) -> bool {
        false
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        self.app.cancel_screenshots();
        self.app.shutdown_autosave();
        if let Some(at_exit) = self.app.services.at_exit.take() {
            at_exit();
        }
    }
}

/// File format hooks for the engine (it stays I/O-agnostic), as the
/// desktop and browser shells install them, without system printers.
fn install_io() {
    cadcraft_io::dwg_worker::allow_in_process();
    cadcraft_engine::cmd::file::set_io(cadcraft_engine::cmd::file::IoHooks {
        read: |b, name| cadcraft_io::read(b, name).map_err(|e| e.to_string()),
        write: |d, name| cadcraft_io::write(d, name).map_err(|e| e.to_string()),
        plot: Some(|d, space, opts| {
            cadcraft_io::plotter::plot(d, space, opts).map_err(|e| e.to_string())
        }),
    });
    cadcraft_engine::cmd::file::set_controlled_read(|b, name, control| {
        cadcraft_io::read_controlled(b, name, control).map_err(|e| e.to_string())
    });
    cadcraft_engine::cmd::file::set_noted_io(cadcraft_engine::cmd::file::NotedIo {
        write: |d, name| {
            cadcraft_io::write_framed_noted(d, name, None).map_err(|e| e.to_string())
        },
        plot: |d, space, opts| {
            cadcraft_io::plotter::plot_noted(d, space, opts).map_err(|e| e.to_string())
        },
    });
    cadcraft_engine::cmd::file::set_image_decoder(|b| {
        cadcraft_io::raster::decode(b).map_err(|e| e.to_string())
    });
    cadcraft_engine::cmd::file::set_write_as(|d, name, o| {
        cadcraft_io::write_with(
            d,
            name,
            &cadcraft_io::SaveOptions { version: o.version, binary: o.binary },
        )
        .map_err(|e| e.to_string())
    });
    cadcraft_engine::cmd::exchange::set_pdf_import(|bytes, options| {
        cadcraft_io::pdf_read::read_json(bytes, options).map_err(|e| e.to_string())
    });
    // AutoLISP's entget, entmake and entmod see entities as DXF groups.
    cadcraft_engine::cmd::file::set_entity_codec(cadcraft_engine::cmd::file::EntityCodec {
        groups: cadcraft_io::entity_groups,
        entity: cadcraft_io::entity_from_groups,
    });
    cadcraft_engine::cmd::file::set_entity_sub_record(cadcraft_io::entity_sub_record);
    cadcraft_engine::cmd::file::set_object_records(cadcraft_io::object_records);
    cadcraft_engine::cmd::file::set_proxies_lost(cadcraft_io::proxies_lost);
    cadcraft_engine::cmd::file::set_dwg_compat_lost(cadcraft_io::dwg_compat_lost);
    cadcraft_engine::cmd::file::set_dwg_notes(cadcraft_io::dwg_notes);
}

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    let mut data_dir: Option<PathBuf> = None;
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment. The settings dir resolves from HOME/XDG.
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("TMPDIR", &dir);
        }
        data_dir = Some(dir);
    }
    install_io();
    // wgpu (Vulkan) first, glow (GLES) as fallback, like upstream desktop.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let data_dir = data_dir.clone();
        let result = eframe::run_native(
            "CADCraft",
            options,
            Box::new(move |cc| {
                cadcraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                // No picker in the pilot: Save As lands in the app-private
                // drawings folder under the suggested name (SAF is future
                // work); Open stays unavailable until then.
                let services = Services {
                    pick_save: data_dir.as_ref().map(|dir| {
                        let drawings = dir.join("drawings");
                        Box::new(move |name: &str| {
                            let _ = std::fs::create_dir_all(&drawings);
                            Some(drawings.join(name).to_string_lossy().into_owned())
                        }) as Box<dyn Fn(&str) -> Option<String>>
                    }),
                    ..Services::default()
                };
                let mut app = CadApp::new(Session::new(), services);
                app.system_languages = vec!["zh-Hans".to_string()];
                let language_migrated = cc
                    .storage
                    .and_then(|s| s.get_string(LANGUAGE_MIGRATION_KEY))
                    .is_some();
                if let Some(profile) =
                    cc.storage.and_then(|s| s.get_string(cadcraft_ui_egui::options::PROFILE_KEY))
                {
                    app.load_profile(&profile);
                }
                if let Some(prefs) =
                    cc.storage.and_then(|s| s.get_string(cadcraft_ui_egui::PREFS_KEY))
                {
                    app.load_prefs(&prefs);
                }
                if let Some(prefs) = cc
                    .storage
                    .and_then(|s| s.get_string(cadcraft_ui_egui::autosave::PREFS_KEY))
                {
                    cadcraft_ui_egui::autosave::load_prefs(&prefs);
                }
                if let Some(dir) = &data_dir {
                    app.enable_autosave(&dir.join("autosave"));
                    let support = dir.join("support");
                    if let Err(e) = std::fs::create_dir_all(&support) {
                        log::warn!("no LISP support folder {}: {e}", support.display());
                    }
                    app.session.set_lisp_support_dir(Some(support));
                }
                // House rules, after saved settings. Language: migrate
                // to Chinese once (fresh install defaults to it via
                // UiState; an upgrade's stored prefs may pin English
                // from the pre-fix build), then respect the user's
                // choice — the marker is persisted in save().
                if !language_migrated {
                    app.ui.interface_language = cadcraft_ui_egui::i18n::Preference::Chinese;
                }
                app.options.interface_scale = 0.5;
                // GPU canvas when wgpu is up (no stencil buffer handed over,
                // as on the web); the CPU canvas path otherwise.
                if let Some(rs) = &cc.wgpu_render_state {
                    app.set_wgpu(rs, None);
                }
                Ok(Box::new(AndroidShell { app }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
