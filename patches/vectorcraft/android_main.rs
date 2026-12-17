//! Android entry for VectorCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/vectorcraft-android/src/lib.rs`,
//! a cdylib NativeActivity loads. It mirrors the web shell's
//! construction (craft embed install with the interface font stack,
//! framework host, `VectorcraftApp` over a fresh `Session`) plus the
//! desktop shell's settings store, rooted in the app-private folder
//! so the workspace and preferences persist. `Services::default`: no
//! file dialogs, system clipboard or downloads in the pilot (SAF is
//! future work); copies stay inside the app, as on the web before its
//! host sets a clipboard.
//!
//! House rules: Simplified Chinese forced (upstream's in-repo
//! `crates/ui-egui/src/i18n/zh-hans.tsv` catalog is compiled in; the
//! Hans face is Noto Sans CJK SC embedded from the pinned craft-fonts
//! input by build.sh, which upstream's native builds do the same
//! way), interface scale 65% default (user device feedback
//! 2026-12-17; apply_patch widens the 75% floor to 50% and defaults
//! the pref to 0.65 on Android; seeded/migrated once via marker
//! below, then a scale the user picks persists), orientation policy
//! + back-confirm + IME
//! blocking live in the Java shell.

use std::path::PathBuf;
use std::sync::Arc;
use std::time::{Duration, Instant};

use craft::host::target::ShellInfo;
use craft::host::{AppInfo, Host};
use craft::settings::{SettingsStore, SharedSettings};
use craft::ui::InstallSpec;
use craft::ui::shell::embed;
use craft::window::system::SystemWindows;
use vectorcraft_engine::Session;
use vectorcraft_ui_egui::{AppSettings, Services, VectorcraftApp, from_app};

/// One-time UI-scale migration marker, in the app-private folder.
/// The old build re-forced 50% after loading saved settings on every
/// launch, so an upgraded install may hold a stored 50% the user
/// never chose. While this marker is absent the entry resets ONLY
/// the scale to 65%; the marker is written after settings save, so
/// a process killed before saving re-migrates next launch. Once
/// present, the saved scale wins.
const UI_SCALE_MARKER: &str = "ui-scale-default-65.v1";

struct AndroidShell {
    app: VectorcraftApp,
    /// The settings store in the app-private folder (`None`: no folder,
    /// preferences live for the session only, as on the web).
    settings: Option<SharedSettings<AppSettings>>,
    scale_marker: Option<PathBuf>,
    last_save: Instant,
}

impl AndroidShell {
    /// Sample the UI state into the store, as the desktop shell's
    /// save_tick does: when a preference was confirmed, else every 2 s.
    fn save_tick(&mut self) {
        let Some(settings) = &self.settings else { return };
        let confirmed = self.app.take_prefs_changed();
        let now = Instant::now();
        if confirmed || now.duration_since(self.last_save) >= Duration::from_secs(2) {
            self.last_save = now;
            let mut store = settings.lock();
            if store.is_persistent() {
                store.set(from_app(&self.app));
                self.write_scale_marker();
            }
            store.tick(now);
        }
    }

    fn write_scale_marker(&self) {
        if let Some(path) = &self.scale_marker {
            let _ = std::fs::write(path, b"1\n");
        }
    }

    fn flush(&self) {
        if let Some(settings) = &self.settings {
            let mut store = settings.lock();
            if store.is_persistent() {
                store.set(from_app(&self.app));
                self.write_scale_marker();
                if let Err(e) = store.flush() {
                    log::warn!("the preferences were not saved: {e}");
                }
            }
        }
    }
}

impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.app.tick(ctx);
        embed::logic(ctx, || self.app.close_decision());
    }

    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        self.app.raw_input(ctx, raw);
        embed::before_input(ctx, |out| self.app.frame_input(out));
    }

    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        embed::before_ui(ui.ctx(), frame);
        self.app.ui(ui);
        self.save_tick();
    }

    // eframe passes the OpenGL context when its glow renderer is built
    // in, as in our crate (wgpu first, glow fallback).
    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        self.flush();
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
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let data_dir = data_dir.clone();
        let result = eframe::run_native(
            "VectorCraft",
            options,
            Box::new(move |cc| {
                let ctx = &cc.egui_ctx;
                // The desktop shell's settings store, in the app-private
                // folder; without one, in-memory only (the web's way).
                let settings = data_dir.as_ref().map(|dir| {
                    let (store, _report) = SettingsStore::<AppSettings>::open_at(dir);
                    SharedSettings::new(store)
                });
                let host = Host::builder(AppInfo {
                    id: vectorcraft_ui_egui::os_window::SETTINGS_APP_ID,
                    name: vectorcraft_ui_egui::os_window::name(),
                    version: vectorcraft_ui_egui::os_window::version(),
                })
                .i18n(vectorcraft_ui_egui::i18n::shared());
                let host = match &settings {
                    Some(settings) => host.settings(Arc::new(settings.clone())).build(),
                    None => host.build(),
                };
                let mut app = VectorcraftApp::new(Session::new(), Services::default());
                if let Some(settings) = &settings {
                    app.ui = settings.lock().get().ui.clone().sanitized();
                    vectorcraft_ui_egui::prefs_dialog::restore(&mut app);
                }
                // House rules, after saved settings so they win on
                // Android. Language is forced every launch; scale is
                // reset to 65% only while the migration marker is absent.
                let scale_marker = data_dir
                    .as_ref()
                    .map(|dir| dir.join(UI_SCALE_MARKER))
                    .filter(|path| !path.exists());
                app.session.prefs.interface_language = "zh-hans".to_string();
                if scale_marker.is_some() {
                    app.session.prefs.ui_scaling = 0.65;
                }
                let fonts = vectorcraft_ui_egui::configure_ui_fonts(ctx, app.ui_language(), None);
                let spec = InstallSpec::new(ShellInfo::current(), Arc::new(SystemWindows))
                    .app_id(vectorcraft_ui_egui::os_window::app_id());
                embed::install(ctx, spec, &fonts).map_err(|e| -> Box<dyn std::error::Error + Send + Sync> { e.into() })?;
                egui_extras::install_image_loaders(ctx);
                host.clone().install(ctx);
                app.host = Arc::new(host);
                app.adopt_context(ctx);
                Ok(Box::new(AndroidShell { app, settings, scale_marker, last_save: Instant::now() }))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
