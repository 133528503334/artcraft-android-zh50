#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/AniCraft checkout.

Usage: apply_patch.py <upstream-dir>

Route (see hidden-notes/anicraft-adapter-research.md): pinned upstream +
our own patch, applied in CI. No third-party Android port code anywhere.

What the patch does:
  1. Cargo.toml: add a cdylib [lib] target on the same src/main.rs; gate the
     desktop-only dependency table (rfd/arboard/craft-*/cli/guide/update…)
     away from Android; add an Android table (eframe android-native-activity
     + cpal). NativeActivity backend matches our Java ShellActivity subclass.
  2. src/**: widen upstream's `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`. Upstream already
     maintains that subset as "no desktop services"; Android joins it.
     src/web.rs is replaced by our file-backed stub (web_stub.rs) with the
     same API. A handful of browser-only expressions are neutralised.
  3. src/main.rs: desktop main()/run() stay desktop-only via (2); add
     `android_main` (NativeActivity) that sets HOME/XDG_CONFIG_HOME/TMPDIR
     from internal_data_path, forces zh-hans (no catalog yet — falls back to
     English until translation lands; not faked), and runs the sample doc.
  4. House rule 50%: prefs default ui_scale = 0.5 on Android and
     SCALE_RANGE widened to 0.5..=2.0 (upstream floor is 0.75). Java-side
     density halving does not reach winit, so it lives here.

Every edit asserts its anchor exists; if upstream moves, this fails loudly
instead of silently producing a wrong build.
"""
import pathlib
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent


def edit(rel, pairs):
    p = UP / rel
    text = p.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            raise SystemExit(f"PATCH ANCHOR MISSING in {rel}: {old[:120]!r}")
        text = text.replace(old, new, 1)
    p.write_text(text, encoding="utf-8")
    print(f"patched {rel}")


# --- 1. Cargo.toml -------------------------------------------------------
edit("Cargo.toml", [
    # cdylib on the same main.rs so NativeActivity can load libanicraft.so
    ('[[bin]]\nname = "anicraft"\npath = "src/main.rs"',
     '[[bin]]\nname = "anicraft"\npath = "src/main.rs"\n\n'
     '# zh50 Android: same entry file as a cdylib for NativeActivity.\n'
     '[lib]\nname = "anicraft"\npath = "src/main.rs"\ncrate-type = ["cdylib"]'),
    # android_main needs env::set_var (unsafe in edition 2024); upstream
    # forbids unsafe workspace-wide, so relax to deny + a scoped allow.
    ('unsafe_code = "forbid"', 'unsafe_code = "deny"'),
    # eframe's accesskit feature compile-errors on Android unless the
    # GameActivity backend is used; we use NativeActivity (shell compat),
    # so drop accesskit from the workspace feature set. The patched tree
    # is only ever built for Android in CI; desktop keeps upstream as-is.
    ('eframe = { version = "0.37", default-features = false, features = ["accesskit", "default_fonts", "wgpu", "glow", "wayland", "x11"] }',
     'eframe = { version = "0.37", default-features = false, features = ["default_fonts", "wgpu", "glow", "wayland", "x11"] }'),
    # desktop-only deps must not be compiled for Android
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
    # Android deps, inserted before the macOS table
    ("[target.'cfg(target_os = \"macos\")'.dependencies]",
     "# zh50 Android: NativeActivity backend (matches our ShellActivity\n"
     "# subclass; GameActivity would not). cpal fork carries jni/ndk deps.\n"
     "[target.'cfg(target_os = \"android\")'.dependencies]\n"
     "eframe = { workspace = true, features = [\"android-native-activity\"] }\n"
     "winit = { git = \"https://github.com/storytold/winit\", "
     "rev = \"0dfcec0\", default-features = false, "
     "features = [\"android-native-activity\"] }\n"
     "cpal = { git = \"https://github.com/storytold/cpal\", "
     "rev = \"a75dc0d8110096ce65e925647a25bf90e7943047\", optional = true }\n\n"
     "[target.'cfg(target_os = \"macos\")'.dependencies]"),
])

# winit rev must be the full pinned rev from upstream's [patch.crates-io];
# resolve it from Cargo.toml instead of trusting the short form above.
cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
import re
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', cargo)
if m:
    cargo = cargo.replace('rev = "0dfcec0"', f'rev = "{m.group(1)}"', 1)
    (UP / "Cargo.toml").write_text(cargo, encoding="utf-8")
    print(f"winit rev pinned to {m.group(1)[:12]}…")
else:
    print("WARNING: full winit rev not found in [patch.crates-io]; short rev kept")

# --- 2. widen wasm cfgs to android across src/ ---------------------------
count = 0
for rs in sorted((UP / "src").rglob("*.rs")):
    if rs.name == "web.rs":
        continue
    text = rs.read_text(encoding="utf-8")
    n = text.count('target_arch = "wasm32"')
    if n:
        text = text.replace(
            'target_arch = "wasm32"',
            'any(target_arch = "wasm32", target_os = "android")')
        rs.write_text(text, encoding="utf-8")
        count += n
print(f"widened {count} wasm cfg sites to include android")

# --- 3. neutralise browser-only expressions ------------------------------
edit("src/platform.rs", [
    # system look: no media queries on Android -> "system doesn't say"
    ('web_sys::window()?.match_media("(prefers-contrast: more)").ok()??.matches().into()',
     'None'),
    ('web_sys::window()?.match_media("(prefers-color-scheme: dark)").ok()??.matches().into()',
     'None'),
    # OS identity: Android is Other, not Web (WEB const stays true: the
    # "no desktop services" behaviour is what we want)
    ('} else if cfg!(any(target_arch = "wasm32", target_os = "android")) {\n    Os::Web',
     '} else if cfg!(target_arch = "wasm32") {\n    Os::Web'),
])
edit("src/drop.rs", [
    ("""            let handles: Vec<web_sys::File> = dropped.iter().filter_map(|f| f.web_file().cloned()).collect();
            let ticket = crate::web::read_dropped(handles);""",
     """            let _ = &dropped;
            let ticket = crate::web::read_dropped(Vec::new());"""),
])

# --- 4. replace web.rs with our Android stub -----------------------------
(UP / "src/web.rs").write_text(
    (HERE / "web_stub.rs").read_text(encoding="utf-8"), encoding="utf-8")
print("installed web_stub.rs as src/web.rs")

# --- 5. main.rs: web module on android too + android_main ----------------
edit("src/main.rs", [
    # gpu_watch is pure wgpu/std and gpu_stage/startup reference it
    # unconditionally; step 2 gated it off Android. Keep it on Android.
    ('#[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\nmod gpu_watch;',
     '#[cfg(not(target_arch = "wasm32"))]\nmod gpu_watch;'),
    # after step 2 this reads cfg(any(wasm32, android)) already for the
    # module decl; assert and keep. The wasm main() must stay wasm-only.
    ("""#[cfg(any(target_arch = "wasm32", target_os = "android"))]
fn main() {
    web::start();
}""",
     """#[cfg(target_arch = "wasm32")]
fn main() {
    web::start();
}

/// Android entry (zh50 patch): NativeActivity loads this cdylib and
/// android-activity calls `android_main`. Sets up the app-private folders
/// upstream expects (HOME/XDG), then runs the sample document. Simplified
/// Chinese is forced here, but AniCraft has no upstream zh catalog yet, so
/// the UI falls back to English until translation + CJK font land.
#[cfg(target_os = "android")]
#[allow(unsafe_code)]
#[unsafe(no_mangle)]
fn android_main(app: winit::platform::android::activity::AndroidApp) {
    if let Some(dir) = app.internal_data_path() {
        // SAFETY: single-threaded at process start, before any other code
        // reads the environment.
        unsafe {
            std::env::set_var("HOME", &dir);
            std::env::set_var("XDG_CONFIG_HOME", dir.join(".config"));
            std::env::set_var("TMPDIR", &dir);
        }
    }
    anicraft_engine::text::Fonts::register(theme::embedded_fonts());
    i18n::force(Some("zh-hans"));
    // wgpu (Vulkan) first, glow (GLES) as fallback, like upstream desktop.
    for renderer in [eframe::Renderer::Wgpu, eframe::Renderer::Glow] {
        let options = eframe::NativeOptions {
            android_app: Some(app.clone()),
            renderer,
            ..Default::default()
        };
        let session = anicraft_engine::Session::new(anicraft_engine::doc::sample::demo());
        let result = eframe::run_native(
            platform::name(),
            options,
            Box::new(move |cc| {
                let mut a = app::App::new(cc, session, None);
                if a.prefs.start_screen {
                    start::open(&mut a);
                }
                Ok(Box::new(a))
            }),
        );
        if result.is_ok() {
            break;
        }
    }
}"""),
])

# --- 6. house rule: UI 50% default ---------------------------------------
edit("src/prefs.rs", [
    ("pub const SCALE_RANGE: std::ops::RangeInclusive<f32> = 0.75..=2.0;",
     "pub const SCALE_RANGE: std::ops::RangeInclusive<f32> = 0.5..=2.0;"),
    ("            ui_scale: 1.0,\n            render_mode:",
     "            ui_scale: if cfg!(target_os = \"android\") { 0.5 } else { 1.0 },\n"
     "            render_mode:"),
])

print("zh50 AniCraft patch applied OK")
