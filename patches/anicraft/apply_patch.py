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
     from internal_data_path, forces zh-hans, and runs the sample doc.
  5. Simplified Chinese (ours): build.rs embeds the LXGW WenKai Lite Hans
     face from CRAFT_FONTS_DIR, theme::install_fonts loads it as a fallback
     in both families, and i18n offers zh-hans only when that face is
     embedded (mirroring upstream's Georgian gate). The catalog itself is
     patches/anicraft/i18n/zh-hans/anicraft.tsv, overlaid onto the pinned
     craft-i18n checkout by build.sh (CRAFT_I18N_DIR); upstream has no
     AniCraft catalog in any language.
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
/// Simplified Chinese is forced here; the zh50 build embeds our own
/// zh-hans catalog (patches/anicraft/i18n/) and the Hans face, without
/// which this falls back to English.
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

# --- 7. Simplified Chinese: Hans face + zh-hans offered -------------------
# Upstream has the full craft-i18n machinery but no AniCraft catalog and no
# CJK face; docs/localisation.md says Chinese needs "a font the app doesn't
# bundle, then a READY entry". This is that, mirroring the Georgian gate:
# build.rs embeds LXGWWenKaiLite-Regular.ttf from CRAFT_FONTS_DIR (pinned
# craft-fonts, same face the sibling zh50 builds use), theme loads it, and
# i18n::ready_codes adds "zh-hans" only when the face is present and valid.
edit("build.rs", [
    ("""const FONTS: [(&str, &str); 4] = [
    ("Inter-Regular.ttf", "UI_FONT"),
    ("JetBrainsMono-Regular.ttf", "MONO_FONT"),
    ("NotoSansGeorgian.ttf", "GEORGIAN_FONT"),
    ("NotoSansHebrew-Regular.ttf", "HEBREW_FONT"),
];""",
     """const FONTS: [(&str, &str); 5] = [
    ("Inter-Regular.ttf", "UI_FONT"),
    ("JetBrainsMono-Regular.ttf", "MONO_FONT"),
    ("NotoSansGeorgian.ttf", "GEORGIAN_FONT"),
    ("NotoSansHebrew-Regular.ttf", "HEBREW_FONT"),
    // zh50: Simplified Chinese (LXGW WenKai Lite, OFL-1.1, craft-fonts).
    ("LXGWWenKaiLite-Regular.ttf", "HANS_FONT"),
];"""),
])
edit("src/theme.rs", [
    ("""pub fn embedded_fonts() -> Vec<std::sync::Arc<[u8]>> {
    [craft_fonts::UI_FONT, craft_fonts::MONO_FONT].into_iter().flatten().map(std::sync::Arc::from).collect()
}""",
     """pub fn embedded_fonts() -> Vec<std::sync::Arc<[u8]>> {
    [craft_fonts::UI_FONT, craft_fonts::MONO_FONT, hans_font()].into_iter().flatten().map(std::sync::Arc::from).collect()
}

/// LXGW WenKai Lite (craft-fonts, OFL-1.1) when this build embedded a face
/// that parses and covers common Simplified Chinese characters. The
/// interface offers zh-hans only then (`i18n::ready_codes`), and
/// `install_fonts` loads the same face under the Georgian/Hebrew guard.
pub fn hans_font() -> Option<&'static [u8]> {
    static FACE: std::sync::OnceLock<Option<&'static [u8]>> = std::sync::OnceLock::new();
    *FACE.get_or_init(|| craft_fonts::HANS_FONT.filter(|b| covers_text(b, "简体中文动画图层帧时间线元件")))
}

/// Whether `bytes` is a valid font file covering every character of `text`.
fn covers_text(bytes: &[u8], text: &str) -> bool {
    let fonts = anicraft_engine::text::Fonts::from_faces([bytes.to_vec()]);
    fonts.layout(text, &anicraft_engine::text::Style::default()).is_ok_and(|laid| laid.missing == 0)
}"""),
    ("""    for (bytes, name) in [(georgian_font(), "craft-noto-sans-georgian"), (hebrew_font(), "craft-noto-sans-hebrew")] {""",
     """    for (bytes, name) in [(georgian_font(), "craft-noto-sans-georgian"), (hebrew_font(), "craft-noto-sans-hebrew"), (hans_font(), "craft-lxgw-wenkai-lite")] {"""),
])
edit("src/i18n/mod.rs", [
    ("""pub fn ready_codes() -> Vec<&'static str> {
    ready_with(crate::theme::georgian_font().is_some())
}

fn ready_with(georgian_face: bool) -> Vec<&'static str> {
    let mut codes = READY.to_vec();
    if georgian_face {
        codes.push("ka");
    }
    codes
}""",
     """pub fn ready_codes() -> Vec<&'static str> {
    ready_with(crate::theme::georgian_font().is_some(), crate::theme::hans_font().is_some())
}

fn ready_with(georgian_face: bool, hans_face: bool) -> Vec<&'static str> {
    let mut codes = READY.to_vec();
    if georgian_face {
        codes.push("ka");
    }
    // zh50: Simplified Chinese, offered when the Hans face is embedded
    // (the catalog is ours; upstream craft-i18n has no AniCraft catalog).
    if hans_face {
        codes.push("zh-hans");
    }
    codes
}"""),
])
edit("src/i18n/tests.rs", [
    ("let offered = |face: bool| Languages::new(&ka, &ready_with(face)).0.list.iter().any(|l| l.code == \"ka\");",
     "let offered = |face: bool| Languages::new(&ka, &ready_with(face, false)).0.list.iter().any(|l| l.code == \"ka\");"),
    ("assert!(!Languages::new(&he, &ready_with(georgian_face)).0.list.iter().any(|l| l.code == \"he\"));",
     "assert!(!Languages::new(&he, &ready_with(georgian_face, false)).0.list.iter().any(|l| l.code == \"he\"));"),
])

print("zh50 AniCraft patch applied OK")
