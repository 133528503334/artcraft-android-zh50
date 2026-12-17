//! Android entry for PhotoCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/photocraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors upstream's browser shell
//! construction (`PhotocraftApp::setup_context` + `with_context` over a
//! fresh `Session`, pro theme, wgpu canvas when the renderer provides
//! one) without the browser or the desktop host wiring: no TCP control
//! server/agents, no tablet reader, no monitor profiles, no print
//! portal, no updater. apply_patch.py widens ui-egui's wasm cfgs to
//! Android, so the UI runs the configuration upstream's web build
//! compiles (web-shaped `Services`: `file_dialog`, `load_prefs` /
//! `save_prefs`, inboxes), and this entry backs those services with the
//! app-private folder instead of browser storage/downloads:
//! preferences persist as `preferences.json`, saves/exports write into
//! `files/` under their suggested name. File › Open has no picker in
//! the pilot (the dialog answers Cancel; SAF is future work), so new
//! documents and the home screen are the entry point, as in the
//! siblings' pilots.
//!
//! House rules: Simplified Chinese forced (upstream zh-hans catalog
//! from craft-i18n + Hans faces from craft-fonts, both embedded at
//! build time by build.sh via CRAFT_I18N_DIR/CRAFT_FONTS_DIR; the
//! native CJK loader in ui-egui picks the Hans face for zh-hans),
//! interface scale 200% default (user device feedback 2026-12-17;
//! apply_patch defaults Android to upstream's `P200` (upstream
//! already ships P200/P250/P300 choices) and keeps our added `P50`
//! choice available; seeded/migrated once via marker below, then a
//! scale the user picks persists), orientation policy +
//! back-confirm + IME blocking live in the Java shell.

use std::path::PathBuf;

use photocraft_engine::Session;
use photocraft_engine::prefs::UiScale;
use photocraft_ui_egui::theme::AppTheme;
use photocraft_ui_egui::{FileDialogAnswer, FileDialogRequest, PhotocraftApp, Services};

/// One-time UI-scale migration marker, in the app-private folder.
/// The old build re-forced 50% after loading saved preferences on
/// every launch, and the next build migrated it to 100%, so an
/// upgraded install may hold a stored 50%/100% the user never
/// chose. While this v2 marker is absent the entry resets
/// ONLY the scale to 200%; the marker is written after the app's
/// save/exit path, so a process killed before saving re-migrates
/// next launch. Once present, the saved scale wins.
const UI_SCALE_MARKER: &str = "ui-scale-default-200.v2";

struct AndroidShell {
    app: Box<PhotocraftApp>,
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
    fn logic(&mut self, ctx: &egui::Context, frame: &mut eframe::Frame) {
        self.app.logic(ctx, frame);
    }

    fn raw_input_hook(&mut self, ctx: &egui::Context, raw_input: &mut egui::RawInput) {
        self.app.raw_input_hook(ctx, raw_input);
    }

    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        self.app.ui(ui, frame);
    }

    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        self.app.save(storage);
        self.write_scale_marker();
    }

    fn on_exit(&mut self, gl: Option<&eframe::glow::Context>) {
        self.app.on_exit(gl);
        self.write_scale_marker();
    }
}

/// The services the browser shell installs, backed by the app-private
/// folder (`None`: in-memory only, saves report an error).
fn services(data_dir: Option<PathBuf>) -> Services {
    let prefs_path = data_dir.as_ref().map(|dir| dir.join("preferences.json"));
    let files_dir = data_dir.as_ref().map(|dir| dir.join("files"));
    let write = {
        let files_dir = files_dir.clone();
        move |path: &str, bytes: &[u8]| -> Result<(), String> {
            let dir = files_dir.as_ref().ok_or("no app-private folder to save into")?;
            std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
            // Only the suggested name is kept: saves land in `files/`,
            // never at a path another platform chose.
            let name = std::path::Path::new(path)
                .file_name()
                .map(|n| n.to_string_lossy().into_owned())
                .filter(|n| !n.is_empty())
                .ok_or("the save has no file name")?;
            std::fs::write(dir.join(name), bytes).map_err(|e| e.to_string())
        }
    };
    Services {
        import: Some(Box::new(|name: &str, bytes: &[u8], opts: &photocraft_io::ImportOptions| {
            photocraft_io::import_with_options(name, bytes, opts)
                .map(|r| (r.document, r.warnings))
                .map_err(|e| e.to_string())
        })),
        export: Some(Box::new(|doc, path: &str, settings: &photocraft_ui_egui::ExportSettings| {
            photocraft_io::export(doc, path, &settings.io_options())
                .map(|r| (r.bytes, r.warnings))
                .map_err(|e| e.to_string())
        })),
        // No file picker in the pilot: Open/Folder cancel (SAF later);
        // Save keeps the suggested name, written by `write` above into
        // the app-private `files/` folder, as the web shell's download
        // keeps the name — but confirmed, so the document is saved.
        file_dialog: Some(Box::new(|request, _parent, reply| match request {
            FileDialogRequest::Save { suggested } => {
                let name = std::path::Path::new(&suggested)
                    .file_name()
                    .map(|n| n.to_string_lossy().into_owned())
                    .unwrap_or(suggested);
                reply.send(Some(FileDialogAnswer::SaveTo(name)));
            }
            FileDialogRequest::Open { .. } | FileDialogRequest::Folder { .. } => reply.send(None),
        })),
        write: Some(Box::new(write.clone())),
        write_new: Some(Box::new(write)),
        load_prefs: prefs_path.clone().map(|path| {
            Box::new(move || std::fs::read_to_string(&path).ok()) as photocraft_ui_egui::LoadTextFn
        }),
        save_prefs: prefs_path.map(|path| {
            Box::new(move |text: &str| {
                if let Some(parent) = path.parent() {
                    std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
                }
                std::fs::write(&path, text).map_err(|e| e.to_string())
            }) as photocraft_ui_egui::SaveTextFn
        }),
        inbox: Some(Default::default()),
        place_inbox: Some(Default::default()),
        ..Default::default()
    }
}

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    let mut data_dir: Option<PathBuf> = None;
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
    // wgpu (Vulkan) first, glow (GLES) as fallback, like the siblings.
    // Upstream ships wgpu only (no glow in either shell); the glow
    // feature is ours, for devices whose Vulkan eframe cannot use —
    // the canvas then composites on the CPU, as upstream's CPU path.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let data_dir = data_dir.clone();
        let result = eframe::run_native(
            "PhotoCraft",
            options,
            Box::new(move |cc| {
                PhotocraftApp::setup_context(&cc.egui_ctx, AppTheme::pro());
                let mut app = PhotocraftApp::with_context(
                    cc.egui_ctx.clone(),
                    Session::new(),
                    services(data_dir.clone()),
                );
                // House rules, after saved preferences load inside
                // with_context, so they win on Android. Language is
                // forced every launch; scale is reset to 200% only
                // while the one-time migration marker is absent.
                let scale_marker = data_dir
                    .as_ref()
                    .map(|dir| dir.join(UI_SCALE_MARKER))
                    .filter(|path| !path.exists());
                let migrate_scale = scale_marker.is_some();
                app.session.edit_prefs(|prefs| {
                    prefs.interface.language = "zh-hans".to_string();
                    if migrate_scale {
                        prefs.interface.ui_scale = UiScale::P200;
                    }
                });
                app.set_theme(&cc.egui_ctx, AppTheme::pro());
                if let Some(rs) = cc.wgpu_render_state.clone() {
                    app.set_wgpu(rs);
                }
                Ok(Box::new(AndroidShell { app, scale_marker }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
