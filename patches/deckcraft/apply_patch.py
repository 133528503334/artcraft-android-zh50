#!/usr/bin/env python3
"""Apply the zh50 Android patch set to a pristine storytold/deckcraft checkout.

Usage: apply_patch.py <upstream-dir>

Route: pinned upstream + our own patch, applied in CI. No third-party
Android port code. DeckCraft splits engine/UI (`crates/ui-egui` library,
desktop/web shells construct `SlideApp` directly), so Android gets a small
new crate `apps/deckcraft-android` (our android_main.rs), mirroring the
web shell's construction (framework `install_headless`, sample deck) with
the desktop shell's frame plumbing (logic/close_path, raw_input_hook/
before_input, settings load/save, AutoRecover) minus desktop services
(no file dialogs / audio device / updater in the pilot; SAF is future
work). Save As lands in the app-private presentations folder.

What the patch does:
  1. Desktop-only code gated away from Android (cfg widening is surgical,
     NOT blanket: threads, background opening, filesystem reads and the
     embedded LXGW WenKai Lite face stay on the native path):
     - ui-egui: the updater (UPDATE_APP, updates_ui module/field/methods,
       tick/show/request-check sites) and the desktop framework window
       install (`framework::install`/`before_ui`, SystemWindows) move to
       `not(any(wasm32, android))`; the presenter-window flag and the
       check-updates command take the single-viewport branch on Android.
     - ui-egui Cargo.toml: craft-update (not-wasm table) becomes
       not-any(wasm, android). The desktop app crate (rfd/arboard/cpal/
       winsafe/fmv-macos-events, eframe accesskit/clipboard/links/
       wayland/x11) is bypassed entirely by the wrapper crate; the
       Android crate enables no accesskit (NativeActivity-incompatible),
       no clipboard/links/wayland/x11.
     - fonts: `/system/fonts` joins the system font scan on Android
       (embedded craft-fonts Hans face is the primary CJK path).
  2. Simplified Chinese (ours, full): upstream has NO localisation
     infrastructure (English literals, no catalog, no language switch;
     docs/localization-parity.md). i18n/zh-hans/deckcraft.tsv is our
     catalog (2671 rows: ui-egui display literals, engine command
     labels/menus, name tables, error/status strings, starter/sample
     deck text, model/anim name tables). It is installed as a const
     `tr()` table in crates/ui-egui/src/i18n.rs (binary search, usable
     in const tables, zh-hans forced -- it is the only language), then:
     - ui-egui display literals are wrapped in `crate::i18n::tr(..)`
       with context exclusions (comparisons, match patterns, JSON keys,
       map/id lookups, stored tab/pane keys, attributes, test modules),
       so stored values and ids stay English and only drawing changes;
       ribbon tab ids likewise stay English and `tab_label` translates.
     - format!-style templates (ui + engine/model/anim) and engine/
       model/anim name/error literals are rewritten in place from the
       catalog (placeholder parity is asserted for every row), because
       those strings are produced below the UI and drawn as values.
     Font names, language native names, key names, hex colours, command
     ids, JSON keys and parameter-spec strings are not catalogued.
  3. House rules: UiState default ui_scale 0.5 on Android (the upstream
     floor is already 0.5: sanitized/framework/frame clamps are
     0.5..=3.0, so no floor patch is needed); the entry seeds 50% only
     when no saved ui.json exists, preserving later user changes.
     Landscape + back-confirm + IME blocking live in the Java shell.
  4. Root Cargo.toml: unsafe_code forbid -> deny (env::set_var).
  5. Install apps/deckcraft-android/{Cargo.toml,src/lib.rs}: cdylib,
     eframe android-native-activity (matches our ShellActivity), winit
     pinned to upstream's fork rev. `apps/*` glob picks it up.

Every anchored edit asserts; if upstream moves, this fails loudly.
First-compile unknowns (craft-* git deps on Android, codec crates,
wgpu Vulkan on device, chrono clock, rayon) are expected CI iteration.
"""
import collections
import pathlib
import re
import sys

UP = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).resolve().parent
WASM = 'target_arch = "wasm32"'
NOT_WASM = '#[cfg(not(target_arch = "wasm32"))]'
NOT_ANY = '#[cfg(not(any(target_arch = "wasm32", target_os = "android")))]'


def edit(rel, pairs):
    p = UP / rel
    text = p.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            raise SystemExit(f"PATCH ANCHOR MISSING in {rel}: {old[:120]!r}")
        text = text.replace(old, new, 1)
    p.write_text(text, encoding="utf-8")
    print(f"patched {rel}")


# --- 1. gate the updater + desktop framework install off Android ---------
# Surgical widening only: every site below is update/window-system code.
# Thread, filesystem and font sites keep the native path on Android.
edit("crates/ui-egui/src/lib.rs", [
    (NOT_WASM + "\npub const UPDATE_APP", NOT_ANY + "\npub const UPDATE_APP"),
    (NOT_WASM + "\nuse dialogs::updates_ui;", NOT_ANY + "\nuse dialogs::updates_ui;"),
    (NOT_WASM + "\n    updates_rt: updates_ui::Runtime,",
     NOT_ANY + "\n    updates_rt: updates_ui::Runtime,"),
    # i18n module (ours, installed in step 3) joins the crate root.
    ("pub mod framework;", "pub mod framework;\npub mod i18n;"),
])
edit("crates/ui-egui/src/dialogs.rs", [
    (NOT_WASM + "\npub(super) mod updates_ui;", NOT_ANY + "\npub(super) mod updates_ui;"),
])
edit("crates/ui-egui/src/app.rs", [
    (NOT_WASM + "\nuse super::updates_ui;", NOT_ANY + "\nuse super::updates_ui;"),
    (NOT_WASM + "\n            updates_rt: updates_ui::Runtime::default(),",
     NOT_ANY + "\n            updates_rt: updates_ui::Runtime::default(),"),
    (NOT_WASM + "\n    pub fn enable_update_checks", NOT_ANY + "\n    pub fn enable_update_checks"),
    (NOT_WASM + "\n    pub fn start_pending_update", NOT_ANY + "\n    pub fn start_pending_update"),
    (NOT_WASM + "\n            updates_ui::tick(self, ctx);",
     NOT_ANY + "\n            updates_ui::tick(self, ctx);"),
    (NOT_WASM + "\n        updates_ui::show(self, &ctx);",
     NOT_ANY + "\n        updates_ui::show(self, &ctx);"),
])
edit("crates/ui-egui/src/app/commands.rs", [
    (NOT_WASM + "\nuse super::updates_ui;", NOT_ANY + "\nuse super::updates_ui;"),
    # Single viewport on Android, like the browser build.
    ('"window": !cfg!(target_arch = "wasm32")',
     '"window": !cfg!(any(target_arch = "wasm32", target_os = "android"))'),
    (NOT_WASM + "\n                updates_ui::request_check(self)?;",
     NOT_ANY + "\n                updates_ui::request_check(self)?;"),
    ('#[cfg(target_arch = "wasm32")]\n                return Err("updates are handled by the browser: reload the page".into());',
     '#[cfg(any(target_arch = "wasm32", target_os = "android"))]\n                return Err("updates are handled by ArtCraft Launcher".into());'),
])
edit("crates/ui-egui/src/framework.rs", [
    (NOT_WASM + "\npub use craft_ui::shell::embed::before_ui;",
     NOT_ANY + "\npub use craft_ui::shell::embed::before_ui;"),
    (NOT_WASM + "\npub fn install(ctx: &egui::Context, forced_x11: bool)",
     NOT_ANY + "\npub fn install(ctx: &egui::Context, forced_x11: bool)"),
])
edit("crates/ui-egui/Cargo.toml", [
    ("[target.'cfg(not(target_arch = \"wasm32\"))'.dependencies]\ncraft-update = { workspace = true }",
     "# zh50 Android: no self-updater (ArtCraft Launcher updates the app).\n"
     "[target.'cfg(not(any(target_arch = \"wasm32\", target_os = \"android\")))'.dependencies]\n"
     "craft-update = { workspace = true }"),
])
# Android system fonts join the scan (embedded Hans face stays primary).
edit("crates/fonts/src/fontdb.rs", [
    ('        dirs.extend(["/usr/share/fonts", "/usr/local/share/fonts"].map(Into::into));',
     '        dirs.extend(["/usr/share/fonts", "/usr/local/share/fonts"].map(Into::into));\n'
     '        // zh50 Android: the system font folder (Noto Sans CJK et al.).\n'
     '        #[cfg(target_os = "android")]\n'
     '        dirs.push("/system/fonts".into());'),
])

# --- 2. house rule: UI 50% default on Android ----------------------------
# Upstream floor is already 0.5 (UiState::sanitized, framework RootEnv
# and app/frame zoom clamps are all 0.5..=3.0); only the default moves.
edit("crates/ui-egui/src/state.rs", [
    ("            ui_scale: 1.0,",
     "            ui_scale: if cfg!(target_os = \"android\") { 0.5 } else { 1.0 },"),
])

# --- 3. Simplified Chinese catalog (ours) --------------------------------
def unesc(s):
    # Single pass: \\n in the TSV is an escaped backslash + n (literal
    # text), \n is a newline. Order matters; do not chain replaces.
    return re.sub(r"\\(n|t|\\)",
                  lambda m: {"n": "\n", "t": "\t", "\\": "\\"}[m.group(1)], s)


catalog = {}
for line in (HERE / "i18n/zh-hans/deckcraft.tsv").read_text(encoding="utf-8").splitlines():
    if not line or line.startswith("#"):
        continue
    parts = line.split("\t")
    if len(parts) != 3 or not parts[1] or not parts[2]:
        raise SystemExit(f"BAD TSV ROW: {line[:120]!r}")
    en, zh = unesc(parts[1]), unesc(parts[2])
    if en in catalog:
        raise SystemExit(f"DUPLICATE English key in deckcraft.tsv: {en!r}")
    catalog[en] = zh
if len(catalog) < 2000:
    raise SystemExit(f"catalog suspiciously small: {len(catalog)} rows")


def placeholders(s):
    s2 = s.replace("{{", "").replace("}}", "")
    return collections.Counter(re.findall(r"\{[^{}]*\}", s2))


def pct(s):
    return collections.Counter(re.findall(r"%(?:\d+\$)?[sdifouxXeEgGc%]", s))


def positional(s):
    # Unnamed placeholders ({} / {:?} / {:.2} ...) consume format args in
    # order, so a translation may not reorder them relative to each other
    # (named {name} and indexed {0} may move freely). Reordering unnamed
    # ones either swaps values silently or, when the types differ, fails
    # to compile (CI run 49674974598: {:?} list vs {} name swapped).
    s2 = s.replace("{{", "").replace("}}", "")
    out = []
    for p in re.findall(r"\{[^{}]*\}", s2):
        if not re.match(r"\{(?:[A-Za-z_][A-Za-z0-9_]*|\d+)(?::[^{}]*)?\}$", p):
            out.append(p)
    out += [t for t in re.findall(r"%(?:\d+\$)?[sdifouxXeEgGc%]", s)
            if "$" not in t]
    return out


for en, zh in catalog.items():
    if placeholders(en) != placeholders(zh) or pct(en) != pct(zh):
        raise SystemExit(f"PLACEHOLDER MISMATCH: {en!r} -> {zh!r}")
    if positional(en) != positional(zh):
        raise SystemExit(f"POSITIONAL PLACEHOLDER ORDER: {en!r} -> {zh!r}")
    if ("…" in en) != ("…" in zh):
        raise SystemExit(f"ELLIPSIS MISMATCH: {en!r} -> {zh!r}")
print(f"catalog: {len(catalog)} rows, placeholder parity OK")


def rust_str(s):
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


rows = "\n".join(
    f"    ({rust_str(en)}, {rust_str(catalog[en])}),"
    for en in sorted(catalog)
)
i18n_rs = '''//! Simplified Chinese interface catalog (zh50 patch, ours -- not upstream).
//!
//! Upstream DeckCraft has no localisation infrastructure: interface strings
//! are English literals with no catalog and no language switch (see
//! docs/localization-parity.md). This module is the zh50 build's catalog,
//! generated by apply_patch.py from patches/deckcraft/i18n/zh-hans/
//! deckcraft.tsv (translated by us). zh-hans is forced: it is the only
//! language this build offers, so `tr` always answers in Simplified
//! Chinese and falls back to the English source for anything uncatalogued
//! (user content, imported names, protocol strings).
//!
//! `tr` is a const fn so display literals in const tables (UI_COMMANDS,
//! galleries) can be wrapped without changing their type. Stored values,
//! ids and file contents are never routed through it by the patch: only
//! drawing sites are wrapped, and engine/model name literals are rewritten
//! in place instead (see apply_patch.py).

/// The zh-hans catalog, sorted by English source for binary search.
static ZH_HANS: &[(&str, &str)] = &[
''' + rows + '''
];

/// Byte-wise equality, usable in const context.
const fn eq(a: &str, b: &str) -> bool {
    let (a, b) = (a.as_bytes(), b.as_bytes());
    if a.len() != b.len() {
        return false;
    }
    let mut i = 0;
    while i < a.len() {
        if a[i] != b[i] {
            return false;
        }
        i += 1;
    }
    true
}

/// Byte-wise ordering matching `str` Ord (UTF-8 byte order), const-usable.
const fn lt(a: &str, b: &str) -> bool {
    let (a, b) = (a.as_bytes(), b.as_bytes());
    let mut i = 0;
    while i < a.len() && i < b.len() {
        if a[i] != b[i] {
            return a[i] < b[i];
        }
        i += 1;
    }
    a.len() < b.len()
}

/// Translate an English interface string to Simplified Chinese (forced
/// zh-hans). Uncatalogued strings pass through unchanged.
pub const fn tr<'a>(en: &'a str) -> &'a str {
    let mut lo = 0;
    let mut hi = ZH_HANS.len();
    while lo < hi {
        let mid = lo + (hi - lo) / 2;
        if eq(ZH_HANS[mid].0, en) {
            return ZH_HANS[mid].1;
        } else if lt(ZH_HANS[mid].0, en) {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    en
}

/// The forced interface language of this build.
pub const LANGUAGE: &str = "zh-hans";
'''
(UP / "crates/ui-egui/src/i18n.rs").write_text(i18n_rs, encoding="utf-8")
print("installed crates/ui-egui/src/i18n.rs")

# --- 4. route display literals through tr() / rewrite in place -----------
# Rust string literal scanner: "..." with escapes, raw r#"..."#, byte
# strings, char literals, line/block comments. Returns (start, end,
# raw_inner, kind). Nothing here executes upstream code; it is text.
def scan(text):
    i, n, out = 0, len(text), []
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if text.startswith("/*", i):
            d, i = 1, i + 2
            while i < n and d:
                if text.startswith("/*", i):
                    d, i = d + 1, i + 2
                elif text.startswith("*/", i):
                    d, i = d - 1, i + 2
                else:
                    i += 1
            continue
        m = re.match(r'(b|r)(#*)"', text[i:]) if c in "br" else None
        if m and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
            kind, hashes = m.group(1), m.group(2)
            start, i = i, i + len(m.group(0))
            if kind == "r":
                end = '"' + hashes
                j = text.find(end, i)
                if j < 0:
                    break
                out.append((start, j + len(end), text[i:j], "raw"))
                i = j + len(end)
                continue
            j = i
            while j < n and text[j] != '"':
                if text[j] == "\\":
                    j += 1
                j += 1
            out.append((start, j + 1, text[i:j], "byte"))
            i = j + 1
            continue
        if c == '"':
            start, i = i, i + 1
            j = i
            while j < n and text[j] != '"':
                if text[j] == "\\":
                    j += 1
                j += 1
            out.append((start, j + 1, text[i:j], "str"))
            i = j + 1
            continue
        if c == "'":
            m = re.match(r"'(\\.|[^'\\])'", text[i:])
            i += len(m.group(0)) if m else 1
            continue
        i += 1
    return out


def runesc(s):
    if "\\" not in s:
        return s
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            c = s[i + 1]
            simple = {"n": "\n", "t": "\t", "r": "\r", "0": "\0",
                      "\\": "\\", '"': '"', "'": "'"}
            if c in simple:
                out.append(simple[c])
                i += 2
            elif c == "u" and i + 2 < len(s) and s[i + 2] == "{":
                j = s.find("}", i)
                out.append(chr(int(s[i + 3:j], 16)))
                i = j + 1
            elif c == "x":
                out.append(chr(int(s[i + 2:i + 4], 16)))
                i += 4
            elif c == "\n":
                i += 2
                while i < len(s) and s[i] in " \t":
                    i += 1
            else:
                out.append(c)
                i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def test_ranges(text):
    """Byte ranges of #[cfg(test)] modules and items (never translated)."""
    ranges = []
    for m in re.finditer(
            r'#\[cfg\(test\)\]\s*(?:#\[[^\]]*\]\s*)*'
            r'(?:pub(?:\([^)]*\))?\s+)?mod\s+\w+\s*\{', text):
        i, d, j = m.end() - 1, 0, m.end() - 1
        while j < len(text):
            if text[j] == "{":
                d += 1
            elif text[j] == "}":
                d -= 1
                if d == 0:
                    break
            j += 1
        ranges.append((m.start(), j + 1))
    for m in re.finditer(
            r'#\[cfg\(test\)\]\s*(?:#\[[^\]]*\]\s*)*'
            r'(?:pub(?:\([^)]*\))?\s+)?(?:fn|const|static|struct|enum|impl|use)\b',
            text):
        j = m.end()
        while j < len(text) and text[j] not in "{;":
            j += 1
        if j < len(text) and text[j] == "{":
            d, k = 0, j
            while k < len(text):
                if text[k] == "{":
                    d += 1
                elif text[k] == "}":
                    d -= 1
                    if d == 0:
                        break
                k += 1
            ranges.append((m.start(), k + 1))
        else:
            ranges.append((m.start(), j + 1))
    return ranges


FORMAT_MACRO = re.compile(
    r'(format|format_args|write|writeln|print|println|eprint|eprintln|panic|'
    r'todo|unimplemented|assert|assert_eq|assert_ne|debug_assert|'
    r'debug_assert_eq|debug_assert_ne|bail|anyhow|info|warn|error|debug|trace)'
    r'!\s*\(\s*(?:&mut\s+[\w.]+\s*,\s*)?$')
SKIP_MACRO = re.compile(
    r'(concat|include_str|include_bytes|env|option_env|cfg|matches)!\s*\([^;]*$')
DENY_METHOD = re.compile(
    r'\.(contains|starts_with|ends_with|strip_prefix|strip_suffix|split|'
    r'rsplit|split_once|rsplit_once|replace|replacen|get|get_mut|'
    r'contains_key|entry|remove|eq_ignore_ascii_case|eq|find|rfind|'
    r'trim_matches|trim_start_matches|trim_end_matches|with|from_id_salt|'
    r'id_salt|get_by_label)\s*\(\s*$')
DENY_FN = re.compile(r'\b(run|execute|find_command|get_by_label)\s*\(\s*$')
STORED_FIELD = re.compile(r'\b(tab|pane|format_tab)\s*[:=]\s*$')


def classify(text, s, e):
    """'format' (rewrite template), 'wrap'/'replace' (display), 'skip'."""
    before = text[max(0, s - 160):s]
    after = text[e:e + 60]
    line_start = text.rfind("\n", 0, s) + 1
    line_before = text[line_start:s]
    line_end = text.find("\n", e)
    line_after = text[e:line_end if line_end >= 0 else len(text)]
    b = before.rstrip()
    a = after.lstrip()
    # Attribute literal: #[... "..." ...]
    if "#[" in line_before and "]" not in line_before.split("#[", 1)[1]:
        return "skip"
    if FORMAT_MACRO.search(before):
        return "format"
    if SKIP_MACRO.search(before):
        return "skip"
    # Comparisons and match patterns keep the English key.
    if b.endswith(("==", "!=", "<=", ">=")) or a.startswith(("==", "!=")):
        return "skip"
    if a.startswith("=>"):
        return "skip"
    if "=>" in line_after and re.fullmatch(r'[\s|"(,]*', line_before):
        return "skip"
    if re.search(r'\b(if|while)\s+let\b[^;{]*$', before):
        return "skip"
    if DENY_METHOD.search(before) or DENY_FN.search(before):
        return "skip"
    if STORED_FIELD.search(before):
        return "skip"
    if re.search(r'[\w\]\)]\[\s*$', before):
        return "skip"  # map indexing key (not `in [` array literal)
    # JSON object key: {"key": ...} (values still translate).
    if a.startswith(":") and b.endswith(("{", ",")) and "json!" in before:
        return "skip"
    return "display"


# Files whose literals are translated. ui wraps; engine/model/anim rewrite.
UI_FILES = [
    p for p in sorted((UP / "crates/ui-egui/src").rglob("*.rs"))
    if "tests" not in p.name and p.name != "control.rs" and p.name != "i18n.rs"
]
REPLACE_FILES = []
for rel in ["crates/engine/src/cmd.rs", "crates/engine/src/icon_data.rs",
            "crates/engine/src/templates.rs", "crates/engine/src/sample.rs",
            "crates/engine/src/lib.rs",
            "crates/model/src/anim.rs", "crates/model/src/theme.rs",
            "crates/model/src/chart.rs", "crates/model/src/defaults.rs",
            "crates/model/src/table.rs", "crates/model/src/trendline.rs",
            "crates/model/src/lib.rs", "crates/model/src/style.rs"]:
    REPLACE_FILES.append(UP / rel)
REPLACE_FILES += [p for p in sorted((UP / "crates/engine/src/cmd").rglob("*.rs"))
                  if "tests" not in p.name]
REPLACE_FILES += [p for p in sorted((UP / "crates/anim/src").rglob("*.rs"))
                  if "tests" not in p.name]

stats = collections.Counter()
routed = set()
for mode, files in [("wrap", UI_FILES), ("replace", REPLACE_FILES)]:
    for p in files:
        text = p.read_text(encoding="utf-8")
        tests = test_ranges(text)
        # Ribbon tab ids are stored keys: contextual()/TABS/DIAGRAM_TAB_ID
        # stay English; tab_label() below translates at drawing time.
        extra_skip = []
        if p.name == "ribbon.rs" and p.parent.name == "src":
            start = text.index("fn contextual(")
            end = text.index("\n", text.index("const TABS:")) + 1
            extra_skip.append((start, end))
        if p.name == "fillui.rs":
            # Gradient kind names are values matched against English
            # patterns below; keep them English, translate at drawing.
            start = text.index("let kind = match &g.shape {")
            end = text.index("\n", text.index('for k in ["Linear", "Radial", "Rectangular", "Path"]')) + 1
            extra_skip.append((start, end))
        edits = []
        for s, e, raw, kind in scan(text):
            if kind != "str":
                continue
            if any(a <= s < b for a, b in tests + extra_skip):
                continue
            val = runesc(raw)
            if val not in catalog:
                continue
            cls = classify(text, s, e)
            if cls == "skip":
                stats["skip"] += 1
                continue
            routed.add(val)
            if cls == "format" or mode == "replace":
                edits.append((s, e, rust_str(catalog[val])))
                stats["rewrite"] += 1
            else:
                edits.append((s, e, "crate::i18n::tr(" + text[s:e] + ")"))
                stats["wrap"] += 1
        if edits:
            for s, e, new in reversed(edits):
                text = text[:s] + new + text[e:]
            p.write_text(text, encoding="utf-8")
print(f"i18n routing: {dict(stats)}; catalog rows routed "
      f"{len(routed)}/{len(catalog)}")
unrouted = sorted(set(catalog) - routed)
if unrouted:
    print(f"WARNING: {len(unrouted)} catalog rows occur only in skipped "
          f"contexts (keys/comparisons/patterns), e.g. {unrouted[:8]!r}")

# Ribbon tabs draw through tab_label. Animation option suffixes
# ("{} In" / "{} Out") are format templates the catalog does carry, so
# routing above already rewrote them in place ("{} 进入" / "{} 退出");
# assert that instead of re-anchoring the English forms, which no
# longer exist at this point (CI run 49666366928 failed exactly there).
edit("crates/ui-egui/src/ribbon.rs", [
    ('fn tab_label(id: &str) -> &str {\n    if id == DIAGRAM_TAB_ID { "Diagram Design" } else { id }\n}',
     'fn tab_label(id: &str) -> &str {\n    // zh50: tab ids stay English (stored/control keys); only the\n'
     '    // drawn label is Simplified Chinese.\n'
     '    crate::i18n::tr(if id == DIAGRAM_TAB_ID { "Diagram Design" } else { id })\n}'),
])
edit("crates/ui-egui/src/panels/fillui.rs", [
    ('egui::ComboBox::from_id_salt((id, "kind")).selected_text(kind)',
     'egui::ComboBox::from_id_salt((id, "kind")).selected_text(crate::i18n::tr(kind))'),
    ("if ui.selectable_label(kind == k, k).clicked() && kind != k {",
     "if ui.selectable_label(kind == k, crate::i18n::tr(k)).clicked() && kind != k {"),
])
_animations = (UP / "crates/ui-egui/src/ribbon/animations.rs").read_text(
    encoding="utf-8")
for _tpl in ('format!("{} 进入",', 'format!("{} 退出",'):
    if _tpl not in _animations:
        raise SystemExit(
            "PATCH ANCHOR MISSING in crates/ui-egui/src/ribbon/"
            f"animations.rs: translated template {_tpl!r} "
            "(catalog routing did not rewrite it)")

# No browser APIs may remain reachable on Android in the UI crate.
for rs in sorted((UP / "crates/ui-egui/src").rglob("*.rs")):
    text = rs.read_text(encoding="utf-8")
    for bad in ("web_sys::", "js_sys::", "wasm_bindgen", "rfd::", "arboard::"):
        if bad in text:
            raise SystemExit(f"DESKTOP/BROWSER API LEFT in {rs.relative_to(UP)}: {bad}")

# --- 5. root: relax unsafe forbid ----------------------------------------
edit("Cargo.toml", [('unsafe_code = "forbid"', 'unsafe_code = "deny"')])

# --- 6. install the Android crate ----------------------------------------
root_cargo = (UP / "Cargo.toml").read_text(encoding="utf-8")
m = re.search(r'winit = \{ git = "https://github\.com/storytold/winit[^"]*", rev = "([0-9a-f]{40})"',
              root_cargo)
if not m:
    raise SystemExit("winit fork rev not found in root Cargo.toml [patch.crates-io]")
winit_rev = m.group(1)

crate = UP / "apps/deckcraft-android"
(crate / "src").mkdir(parents=True, exist_ok=True)
(crate / "Cargo.toml").write_text(f'''# zh50 Android entry crate (ours, installed by patches/deckcraft).
# Not upstream: upstream has no Android code. NativeActivity backend to
# match our Java ShellActivity subclass. No accesskit (incompatible
# with NativeActivity), no wayland/x11/links/clipboard.
[package]
name = "deckcraft-android"
description = "DeckCraft Android entry (zh50 patch)"
version.workspace = true
edition.workspace = true
license.workspace = true
publish = false

[lints]
workspace = true

[lib]
name = "deckcraft"
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
deckcraft-engine = {{ workspace = true }}
deckcraft-ui-egui = {{ workspace = true }}
egui = {{ workspace = true }}
eframe = {{ workspace = true, features = ["default_fonts", "wgpu", "glow", "android-native-activity"] }}
serde_json = {{ workspace = true }}
log = {{ workspace = true }}
winit = {{ git = "https://github.com/storytold/winit", rev = "{winit_rev}", default-features = false, features = ["android-native-activity"] }}
''', encoding="utf-8")
(crate / "src/lib.rs").write_text(
    (HERE / "android_main.rs").read_text(encoding="utf-8"), encoding="utf-8")
print(f"installed apps/deckcraft-android (winit rev {winit_rev[:12]}…)")
print("zh50 DeckCraft patch applied OK")
