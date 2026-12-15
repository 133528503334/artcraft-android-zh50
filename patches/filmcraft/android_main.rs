//! Android entry for FilmCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/filmcraft-android/src/lib.rs`, a
//! cdylib NativeActivity loads. It mirrors the desktop/web shells'
//! construction without desktop services: a `Session::default()`
//! (FsServices, so projects/media resolve on the real filesystem inside
//! the app-private folder), auto-save + crash-recovery journal in that
//! folder (desktop `start_autosave`), the startup project the
//! preferences ask for (demo project by default, as desktop/web open),
//! the craft runtime headless (web shell's `install_headless`; the
//! desktop `framework::install` window services are gated out by the
//! patch), and the GPU compositor when wgpu is up. No file dialogs
//! (hooks stay `None`; SAF is future work), no audio output (cpal is
//! desktop-app-only upstream; playback runs silent on the wall clock),
//! no control server, no updater (gated out), no hardware decoders
//! (`filmcraft-platform` is desktop-only; the pure-Rust craft-video /
//! craft-audio codecs decode), and no Whisper/neural voices (engine
//! features stay off, as in the web build).
//!
//! House rules: Simplified Chinese forced (upstream's in-repo
//! `i18n/zh-cn.tsv` catalog is compiled in; the Hans face is embedded
//! from the pinned craft-fonts input by build.sh, which is what
//! upstream's release builds do — without it `apply_prefs` would fall
//! back to English), UI scale 50% (apply_patch adds "50" to the
//! upstream UI_SCALES choice list, whose floor was 75%, and the entry
//! forces the preference after loading saved settings), landscape +
//! back-confirm + IME blocking live in the Java shell.

use std::path::PathBuf;

use filmcraft_engine::Session;
use filmcraft_engine::autosave::AutosaveConfig;
use filmcraft_ui_egui::FilmcraftApp;
use filmcraft_ui_egui::i18n::Language;
use serde_json::json;

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    let mut data_dir: Option<PathBuf> = None;
    if let Some(dir) = app.internal_data_path() {
        let film_data = dir.join("filmcraft-data");
        // SAFETY: single-threaded at process start, before anything reads
        // the environment. Upstream resolves its data/config/cache
        // folders from FILMCRAFT_DATA_DIR, else XDG_*/HOME on Unix.
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("XDG_DATA_HOME", dir.join(".local/share"));
            std::env::set_var("XDG_CACHE_HOME", dir.join(".cache"));
            std::env::set_var("TMPDIR", &dir);
            std::env::set_var("FILMCRAFT_DATA_DIR", &film_data);
        }
        data_dir = Some(film_data);
    }
    // Panics go to <data dir>/crash-<day>.log (apply_patch keeps the
    // native crash-log writer on Android instead of the web no-op).
    filmcraft_ui_egui::crash::install(data_dir.clone());
    // wgpu (Vulkan) first, glow (GLES) as fallback, like the siblings.
    // The GPU compositor only attaches on wgpu; glow composites on the
    // CPU, as upstream's WebGL2 build does.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let data_dir = data_dir.clone();
        let result = eframe::run_native(
            "FilmCraft",
            options,
            Box::new(move |cc| {
                filmcraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                filmcraft_ui_egui::install_ime_reset_callbacks(&cc.egui_ctx);
                let mut session = Session::default();
                if let Some(dir) = &data_dir {
                    // Loads preferences.json from the data dir and starts
                    // the auto-save/recovery worker, as on desktop. The
                    // local UTC offset stays the AutosaveConfig default
                    // (0): auto-save file names are UTC in the pilot.
                    if let Err(e) = session.start_autosave(AutosaveConfig::new(dir.clone())) {
                        log::warn!("auto-save and crash recovery unavailable: {e}");
                    }
                }
                // House rules, after saved settings so they win on Android.
                session.prefs.general.interface_language = "zh-cn".to_string();
                session.prefs.appearance.ui_scale = "50".to_string();
                // Startup project, as the desktop shell decides it (no
                // files were handed to us): most recent, empty, or the
                // demo project. A recovery candidate is offered by the
                // app itself instead of opening the demo over it.
                if session.recovery_candidates().is_empty() {
                    match session.prefs.general.at_startup.as_str() {
                        "openMostRecent" => {
                            let recent = session
                                .prefs
                                .general
                                .recent_projects
                                .iter()
                                .find(|p| std::path::Path::new(p).exists())
                                .cloned();
                            match recent {
                                Some(p) => {
                                    if let Err(e) = session.execute("file.open", json!({"path": p})) {
                                        log::error!("{e}");
                                    }
                                }
                                None => {
                                    let _ = session.execute("file.openDemoProject", json!({}));
                                }
                            }
                        }
                        "emptyProject" => {}
                        _ => {
                            let _ = session.execute("file.openDemoProject", json!({}));
                        }
                    }
                }
                let mut app = FilmcraftApp::new(session);
                // House rule again on the UI state itself: apply_prefs
                // re-derives it from the forced preference on the first
                // frame, this covers the frames before that.
                app.ui.language = Language::ZhCn;
                filmcraft_ui_egui::i18n::set_current(Language::ZhCn);
                // Settings ▸ Interface Language ▸ System Language, if the
                // user picks it later: answer Simplified Chinese.
                app.hooks.system_languages = Some(Box::new(|| vec!["zh-CN".to_string()]));
                if let Some(rs) = cc.wgpu_render_state.clone() {
                    app.set_wgpu(rs);
                }
                Ok(Box::new(app))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
