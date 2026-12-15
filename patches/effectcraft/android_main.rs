//! Android entry for EffectCraft (zh50 patch, ours — not upstream code).
//!
//! Installed by apply_patch.py as `apps/effectcraft-android/src/lib.rs`,
//! a cdylib NativeActivity loads. It mirrors the desktop shell's session
//! wiring (host session, config dir, settings, startup scripts, crash
//! recovery, demo project on first run) without desktop services: no
//! file dialogs (SAF is future work), no audio device (cpal is
//! desktop-only upstream), no agents/updater (gated out by the patch).
//! `EffectcraftApp` itself implements `eframe::App`, so it is handed to
//! eframe directly, as the desktop/web shells' wrappers delegate to it.
//!
//! House rules: Simplified Chinese forced (upstream zh-hans catalogs
//! plus our completion rows injected by apply_patch.py; the embedded
//! LXGW WenKai Lite Hans face renders it), UI scale 50% default
//! (apply_patch widens the 75% floor to 50), landscape + back-confirm
//! + IME blocking live in the Java shell.

use std::sync::Arc;

use effectcraft_ui_egui::EffectcraftApp;
use serde_json::json;

#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before anything reads
        // the environment.
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("TMPDIR", &dir);
            // Settings/recovery/models live in the app-private folder.
            std::env::set_var("EFFECTCRAFT_CONFIG_DIR", dir.join("effectcraft-config"));
        }
    }
    // wgpu (Vulkan) first, glow (GLES) as fallback, like the siblings.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let result = eframe::run_native(
            "EffectCraft",
            options,
            Box::new(|cc| {
                effectcraft_ui_egui::framework::install_headless(&cc.egui_ctx);
                EffectcraftApp::install_ime_reset_hooks(&cc.egui_ctx);
                let gpu_failures =
                    effectcraft_ui_egui::gpu_failure::GpuFailureBridge::new(&cc.egui_ctx);
                if let Some(rs) = &cc.wgpu_render_state {
                    let errors = gpu_failures.clone();
                    rs.device.on_uncaptured_error(Arc::new(move |error| {
                        let message = format!("uncaptured GPU error: {error}");
                        if errors.report(&message, false) {
                            log::error!("{message}");
                        }
                    }));
                    let lost = gpu_failures.clone();
                    rs.device.set_device_lost_callback(move |reason, message| {
                        lost.report(&format!("GPU device lost ({reason:?}): {message}"), true);
                    });
                }
                let mut session = effectcraft_host::session();
                session.check_footage_on_open = true;
                session.autosave.background = true;
                if let Some(dir) = effectcraft_host::config_dir() {
                    session.config =
                        Some(Arc::new(effectcraft_engine::config::DirConfig::new(dir)));
                }
                session.load_settings();
                // House rules, after saved settings so they win on Android.
                session.prefs.general.language = "zh-hans".to_string();
                session.prefs.appearance.ui_scale = 50;
                let _ = session.execute("file.runStartupScripts", json!({}));
                let recovery = session.begin_recovery();
                // First run (nothing restored): the demo project, as the
                // web shell opens when nothing is restored.
                if recovery.is_none() {
                    let _ = session.execute("file.openDemoProject", json!({}));
                }
                let _ = session.execute("window.restoreScriptPanels", json!({}));
                let mut app = EffectcraftApp::new(session);
                app.set_gpu_failure_bridge(gpu_failures);
                if let Some(r) = recovery {
                    app.offer_recovery(r);
                }
                Ok(Box::new(app))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}
