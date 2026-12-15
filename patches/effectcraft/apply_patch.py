#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/effectcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. EffectCraft splits engine/UI (`crates/ui-egui`
library, desktop/web shells construct `EffectcraftApp` directly), so
Android gets a small new crate `apps/effectcraft-android` (our
android_main.rs), mirroring the desktop shell's session wiring minus
desktop services (no file dialogs / audio device / agents / updater in
the pilot; SAF is future work).

What the patch does:
  1. crates/ui-egui/src/**: widen `target_arch = "wasm32"` cfgs to
     `any(target_arch = "wasm32", target_os = "android")`. The UI crate
     has no browser APIs (asserted). This gates out the agents module,
     UPDATE_APP / craft-update, framework::before_ui and the system-font
     probe (Android gets the embedded Hans face from (6) instead).
  2. Desktop deps gated away from Android:
     - ui-egui Cargo.toml: the not-wasm table (craft-update/automation/
       control, pollster, sys-locale) becomes not-any(wasm, android);
       eframe `accesskit`/`clipboard` move to a not-android table
       (accesskit is NativeActivity-incompatible — AniCraft lesson;
       egui's accesskit *types* stay, they are unconditional).
     - engine: effectcraft-sam2 (candle) moves to not-any(wasm,
       android) and its three call sites in analysis/models.rs follow;
       memory-stats/same-file/tempfile stay (native filesystem).
     - host: helper-host (child processes) and the plugin `wasm`
       feature move to not-any(wasm, android); helper_hooks follows.
     The desktop app crate (rfd/arboard/cpal/zbus/muda/winsafe,
     wayland/x11/links) is bypassed entirely by the wrapper crate.
  3. Simplified Chinese completion (ours): upstream zh-hans already
     covers menus 635/635, effect names 308/308 + 21 categories, and
     1087 panel rows. i18n/zh-hans-extra.tsv (2654 rows, translated by
     us) is injected into the panel catalog `SIMPLIFIED_CHINESE` in
     crates/ui-egui/src/i18n/ui.rs: the 214 panel strings upstream
     lacks, 1506 effect parameter names, 131 parameter-group names and
     803 popup-option labels. Property-name drawing sites
     (effect_controls rows, timeline, properties panel) and the popup
     option label are routed through `tr()` so parameter names draw in
     Chinese; stored names/project files are untouched, and a name
     with no row (user-renamed) draws verbatim.
  4. House rules: prefs defaults language zh-hans + ui_scale 50 on
     Android; the 75% floor (clamp + settings slider) widens to 50.
     android_main also forces both after load_settings.
  5. CJK font: theme::install registers an embedded Hans face on
     Android (assets/fonts/zh50-hans.ttf, staged by build.sh from the
     pinned storytold/craft-fonts LXGW WenKai Lite, OFL-1.1 — the same
     face the sibling zh50 builds embed). Upstream bundles no CJK
     font and the system-font probe is gated out by (1).
  6. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
  7. Install apps/effectcraft-android/{Cargo.toml,src/lib.rs}:
     cdylib, eframe android-native-activity (matches our
     ShellActivity), winit pinned to upstream's fork rev. `apps/*`
     glob picks it up.

Every anchored edit asserts; if upstream moves, this fails loudly.
First-compile unknowns (craft-* git deps, codec crates, boa, wgpu
Vulkan on device, memory-stats) are expected CI iteration.
"""
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
WIDENED = 'any(target_arch = "wasm32", target_os = "android")'


def edit(rel, pairs):
    p = UP / rel
    text = p.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            raise SystemExit(f"PATCH ANCHOR MISSING in {rel}: {old[:120]!r}")
        text = text.replace(old, new, 1)
    p.write_text(text, encoding="utf-8")
    print(f"patched {rel}")


# --- 1. widen wasm cfgs in the UI crate ----------------------------------
count = 0
for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    text = rs.read_text(encoding="utf-8")
    n = text.count(WASM)
    if n:
        rs.write_text(text.replace(WASM, WIDENED), encoding="utf-8")
        count += n
print(f"widened {count} wasm cfg sites in crates/ui-egui to include android")

for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    text = rs.read_text(encoding="utf-8")
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen"):
        if bad in text:
            raise SystemExit(f"BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 2. gate desktop deps -------------------------------------------------
edit("crates/ui-egui/Cargo.toml", [
    ('eframe = { workspace = true, features = ["default_fonts", "wgpu", "accesskit", "clipboard"] }',
     'eframe = { workspace = true, features = ["default_fonts", "wgpu"] }'),
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
    # accesskit/clipboard stay on desktop+web, never on Android.
    ("[features]",
     "# zh50 Android: no accesskit adapter (NativeActivity-incompatible)\n"
     "# and no arboard clipboard; egui's accesskit types are unconditional.\n"
     "[target.'cfg(not(target_os = \"android\"))'.dependencies]\n"
     'eframe = { workspace = true, features = ["accesskit", "clipboard"] }\n\n'
     "[features]"),
])

# Engine: SAM2/candle is native-desktop only; Android takes the wasm
# path for model loading (classical/MobileSAM registry models only).
edit("crates/engine/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]\n"
     "memory-stats = { workspace = true }\n"
     "same-file = { workspace = true }\n"
     "tempfile = { workspace = true }\n"
     "effectcraft-sam2 = { workspace = true }",
     "[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]\n"
     "memory-stats = { workspace = true }\n"
     "same-file = { workspace = true }\n"
     "tempfile = { workspace = true }\n\n"
     "# zh50 Android: candle/SAM2 does not build for Android; the wasm\n"
     "# model path (registry models only) applies there too.\n"
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]\n"
     "effectcraft-sam2 = { workspace = true }"),
])
models = UP / "crates/engine/src/analysis/models.rs"
text = models.read_text(encoding="utf-8")
for old, new in [
    ('    #[cfg(not(target_arch = "wasm32"))]\n    if effectcraft_sam2::mask::SIZES',
     '    #[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\n    if effectcraft_sam2::mask::SIZES'),
    ('        #[cfg(not(target_arch = "wasm32"))]\n        let (recommended, hint) = (effectcraft_sam2::mask::recommended()',
     '        #[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\n        let (recommended, hint) = (effectcraft_sam2::mask::recommended()'),
    ('        #[cfg(target_arch = "wasm32")]\n        let (recommended, hint) = (false, None::<String>);',
     '        #[cfg(any(target_arch = "wasm32", target_os = "android"))]\n        let (recommended, hint) = (false, None::<String>);'),
    ('    models_for_platform(task, cfg!(target_arch = "wasm32"))',
     '    models_for_platform(task, cfg!(any(target_arch = "wasm32", target_os = "android")))'),
]:
    if old not in text:
        raise SystemExit(f"PATCH ANCHOR MISSING in crates/engine/src/analysis/models.rs: {old[:120]!r}")
    text = text.replace(old, new, 1)
models.write_text(text, encoding="utf-8")
print("patched crates/engine/src/analysis/models.rs (sam2 gated off Android)")

# Host: external helpers are child processes and wasm plug-ins need the
# wasmi feature; both stay desktop-only, like the web build.
edit("crates/host/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]",
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]"),
])
edit("crates/host/src/lib.rs", [
    ('#[cfg(not(target_arch = "wasm32"))]\nfn helper_hooks()',
     '#[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\nfn helper_hooks()'),
    ('#[cfg(target_arch = "wasm32")]\nfn helper_hooks()',
     '#[cfg(any(target_arch = "wasm32", target_os = "android"))]\nfn helper_hooks()'),
    ('    #[cfg(not(target_arch = "wasm32"))]\n    effectcraft_helper_host::stop_all();',
     '    #[cfg(not(any(target_arch = "wasm32", target_os = "android")))]\n    effectcraft_helper_host::stop_all();'),
])

# --- 3. Simplified Chinese completion ------------------------------------
# Inject our extra rows into the panel catalog. Anchor: the zh table's
# closing `];` right before the Swedish table.
extra = []
for line in (HERE / "i18n/zh-hans-extra.tsv").read_text(encoding="utf-8").splitlines():
    if not line or line.startswith("#"):
        continue
    en, _, zh = line.partition("\t")
    if not en or not zh:
        raise SystemExit(f"BAD TSV ROW: {line[:120]!r}")
    if en.count("{}") != zh.count("{}"):
        raise SystemExit(f"PLACEHOLDER MISMATCH: {en!r} -> {zh!r}")
    extra.append((en, zh))
if len({en for en, _ in extra}) != len(extra):
    raise SystemExit("DUPLICATE English keys in zh-hans-extra.tsv")

ui_rs = UP / "crates/ui-egui/src/i18n/ui.rs"
text = ui_rs.read_text(encoding="utf-8")
zh_start = text.index("const SIMPLIFIED_CHINESE: &[(&str, &str)] = &[")
zh_end = text.index("\n];", zh_start)
existing = text[zh_start:zh_end]
for en, _ in extra:
    if f'("{en}",' in existing or f'(\n        "{en}",' in existing:
        raise SystemExit(f"zh row already upstream, drop from TSV: {en!r}")


def rust_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


rows = "\n".join(f"    ({rust_str(en)}, {rust_str(zh)})," for en, zh in extra)
text = (text[:zh_end]
        + "\n    // zh50 Android: Simplified Chinese completion (ours, "
          "patches/effectcraft/i18n/zh-hans-extra.tsv): panel strings\n"
          "    // upstream lacks plus effect parameter/group/popup names.\n"
        + rows + text[zh_end:])
ui_rs.write_text(text, encoding="utf-8")
print(f"injected {len(extra)} zh-hans rows into crates/ui-egui/src/i18n/ui.rs")

# Property names draw through tr() (stored names untouched).
edit("crates/ui-egui/src/panels/effect_controls/rows.rs", [
    ("p.with_clip_rect(name_clip.intersect(p.clip_rect())).text(pos2(swr.max.x + 6.0, cy), Align2::LEFT_CENTER, &prop.name, Tokens::ui(12.0), t.text);",
     "p.with_clip_rect(name_clip.intersect(p.clip_rect())).text(pos2(swr.max.x + 6.0, cy), Align2::LEFT_CENTER, crate::i18n::tr(&prop.name), Tokens::ui(12.0), t.text);"),
    ("let label = p.text(pos2(cr.max.x + 6.0, cy), Align2::LEFT_CENTER, &prop.name, Tokens::ui(12.0), t.text_dim);",
     "let label = p.text(pos2(cr.max.x + 6.0, cy), Align2::LEFT_CENTER, crate::i18n::tr(&prop.name), Tokens::ui(12.0), t.text_dim);"),
    # Popup options draw translated; the stored index is unchanged.
    ("    if let ParamUi::Popup { options } = &prop.ui {\n"
     "        let widest = options.iter().map(|o| p.layout_no_wrap(o.clone(), Tokens::ui(11.5), t.text).size().x).fold(0.0, f32::max);",
     "    if let ParamUi::Popup { options } = &prop.ui {\n"
     "        let options: Vec<String> = options.iter().map(|o| crate::i18n::tr(o).to_string()).collect();\n"
     "        let options = &options;\n"
     "        let widest = options.iter().map(|o| p.layout_no_wrap(o.clone(), Tokens::ui(11.5), t.text).size().x).fold(0.0, f32::max);"),
    ("let name = p.text(pos2(tw.max.x + 6.0, r.center().y), Align2::LEFT_CENTER, &sg.name, Tokens::ui(12.0), t.text);",
     "let name = p.text(pos2(tw.max.x + 6.0, r.center().y), Align2::LEFT_CENTER, crate::i18n::tr(&sg.name), Tokens::ui(12.0), t.text);"),
])
edit("crates/ui-egui/src/panels/properties.rs", [
    ("p.text(pos2(r.min.x + 42.0, cy), Align2::LEFT_CENTER, &pr.name, Tokens::ui(12.0), t.text);",
     "p.text(pos2(r.min.x + 42.0, cy), Align2::LEFT_CENTER, crate::i18n::tr(&pr.name), Tokens::ui(12.0), t.text);"),
])
edit("crates/ui-egui/src/panels/timeline.rs", [
    ("lp.text(pos2(indent + 82.0, cy), Align2::LEFT_CENTER, &prop.name, Tokens::ui(11.5), t.text);",
     "lp.text(pos2(indent + 82.0, cy), Align2::LEFT_CENTER, crate::i18n::tr(&prop.name), Tokens::ui(11.5), t.text);"),
    ('let pname = if prop.has_expression() { format!("{base}  =") } else { base };',
     'let pname = if prop.has_expression() { format!("{}  =", crate::i18n::tr(&base)) } else { crate::i18n::tr(&base).to_string() };'),
    ("        None => (name.clone(), false),",
     "        None => (crate::i18n::tr(name).to_string(), false),"),
])

# --- 4. house-rule defaults + scale floor --------------------------------
edit("crates/engine/src/settings/prefs/sections.rs", [
    ('    language: String = "system".into(),',
     '    language: String = if cfg!(target_os = "android") { "zh-hans".into() } else { "system".into() },'),
    ("    ui_scale: u32 = 100,",
     "    ui_scale: u32 = if cfg!(target_os = \"android\") { 50 } else { 100 },"),
])
edit("crates/engine/src/settings/prefs/document.rs", [
    ("self.appearance.ui_scale = self.appearance.ui_scale.clamp(75, 200);",
     "self.appearance.ui_scale = self.appearance.ui_scale.clamp(50, 200);"),
])
edit("crates/engine/src/settings/prefs/dialog.rs", [
    ('s("appearance.uiScale", "UI Scale", Kind::Int(75, 200, "%"), true),',
     's("appearance.uiScale", "UI Scale", Kind::Int(50, 200, "%"), true),'),
])

# --- 5. embedded CJK font (staged by build.sh) ---------------------------
edit("crates/ui-egui/src/theme.rs", [
    ('static NOTO_SYMBOLS2: &[u8] = include_bytes!("../../../assets/fonts/NotoSansSymbols2-Regular.ttf");',
     'static NOTO_SYMBOLS2: &[u8] = include_bytes!("../../../assets/fonts/NotoSansSymbols2-Regular.ttf");\n'
     '/// zh50 Android: embedded Hans face (LXGW WenKai Lite, OFL-1.1, from\n'
     '/// storytold/craft-fonts; build.sh stages it here). Upstream bundles\n'
     '/// no CJK font and Android has no system-font probe in this build.\n'
     '#[cfg(target_os = "android")]\n'
     'static ZH50_HANS: &[u8] = include_bytes!("../../../assets/fonts/zh50-hans.ttf");'),
    ("    install_script_fallbacks(&mut fonts, language);",
     "    // zh50 Android: the embedded Hans face joins every family as the\n"
     "    // CJK fallback (the system-font probe below is desktop-only).\n"
     "    #[cfg(target_os = \"android\")]\n"
     "    {\n"
     "        fonts.font_data.insert(\"zh50-hans\".into(), Arc::new(FontData::from_static(ZH50_HANS)));\n"
     "        for stack in fonts.families.values_mut() {\n"
     "            stack.push(\"zh50-hans\".into());\n"
     "        }\n"
     "    }\n"
     "    install_script_fallbacks(&mut fonts, language);"),
])

# --- 6. root: relax unsafe forbid ----------------------------------------
# Android crate enables eframe glow -> on_exit takes the glow context.
edit("crates/ui-egui/src/app.rs", [
    ("    fn on_exit(&mut self) {",
     "    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {"),
])

edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 7. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"', root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/effectcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/effectcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links/clipboard.
[package]
name = "effectcraft-android"
description = "EffectCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "effectcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
effectcraft-engine = {{ workspace = true }}
effectcraft-host = {{ workspace = true }}
effectcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity", "persistence"] }}
serde_json = {{ workspace = true }}
log = {{ workspace = true }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/effectcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 EffectCraft patch applied OK")
