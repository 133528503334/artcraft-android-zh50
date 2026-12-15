//! Android stand-in for upstream `src/web.rs` (zh50 patch, ours — not upstream code).
//!
//! Upstream gates every desktop-only service behind `cfg(target_arch = "wasm32")`
//! and routes it through this module. The Android patch widens those cfgs to
//! `any(target_arch = "wasm32", target_os = "android")`, so Android needs the
//! same API surface with native implementations instead of browser ones:
//!
//! * preferences / thumbnails / recovery copies: plain files under
//!   `$HOME/.config/anicraft/storage/` (`android_main` sets `HOME` to the
//!   app's internal data path before anything reads it);
//! * file picker / downloads / drag-and-drop / guide pages: not available in
//!   the pilot (no SAF/JNI bridge yet) — calls are honest no-ops, the UI
//!   already explains unavailable commands via `platform::unavailable`.
//!
//! Simplified Chinese note: AniCraft has no upstream i18n catalog at all, so
//! this pilot still shows English. Translation + CJK font is separate work;
//! nothing here pretends otherwise.

use crate::platform::Picked;
use anicraft_engine::doc::Document;
use anicraft_engine::recovery::{Entry, Outcome, RecoveryMeta, WriteStats};
use std::cell::RefCell;
use std::path::{Path, PathBuf};

/// Where the preferences are kept (same key upstream's web build uses).
pub const PREFS_KEY: &str = "anicraft.prefs";
const RECOVERY_PREFIX: &str = "anicraft.recovery.";

/// Files read from a drop: each one's name, and its bytes or why not.
pub type ReadFiles = Vec<(String, Result<Vec<u8>, String>)>;

fn storage_dir() -> Option<PathBuf> {
    let home = std::env::var_os("HOME")?;
    Some(PathBuf::from(home).join(".config").join("anicraft").join("storage"))
}

fn key_path(key: &str) -> Option<PathBuf> {
    // Keys are ours/upstream's (`anicraft.prefs`, `anicraft.thumb.<hash>`, …);
    // refuse anything that could escape the storage folder.
    if key.is_empty() || key.contains('/') || key.contains('\\') || key.contains("..") {
        return None;
    }
    Some(storage_dir()?.join(key))
}

pub fn storage_get(key: &str) -> Option<String> {
    std::fs::read_to_string(key_path(key)?).ok()
}

pub fn storage_set(key: &str, value: &str) -> Result<(), String> {
    let path = key_path(key).ok_or_else(|| "no storage folder".to_string())?;
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    std::fs::write(&path, value).map_err(|e| e.to_string())
}

fn storage_remove(key: &str) {
    if let Some(path) = key_path(key) {
        let _ = std::fs::remove_file(path);
    }
}

fn storage_keys() -> Vec<String> {
    let Some(dir) = storage_dir() else { return Vec::new() };
    let Ok(entries) = std::fs::read_dir(dir) else { return Vec::new() };
    entries
        .filter_map(|e| e.ok())
        .filter_map(|e| e.file_name().into_string().ok())
        .collect()
}

/// No file picker in the pilot: opening/saving via dialogs does nothing yet
/// (sample document + autosave recovery still work). SAF bridge is future work.
pub fn pick_file(_cmd: &'static str, _exts: &[&str]) {}

pub fn take_picked() -> Option<Picked> {
    None
}

pub fn drag_pos() -> Option<(f32, f32)> {
    None
}

pub fn clear_drag_pos() {}

/// Dropped files never arrive on Android (no drag source); ticket is inert.
pub fn read_dropped(_files: Vec<()>) -> u64 {
    0
}

pub fn take_dropped() -> Option<(u64, ReadFiles)> {
    None
}

/// Exports land in the app's internal `Downloads` folder instead of a browser
/// download. (Not user-visible until a SAF/share bridge exists — pilot only.)
pub fn download(path: &Path, data: &[u8]) {
    let name = path.file_name().map_or_else(|| "download".to_string(), |n| n.to_string_lossy().into_owned());
    if let Some(home) = std::env::var_os("HOME") {
        let dir = PathBuf::from(home).join("Downloads");
        if std::fs::create_dir_all(&dir).is_ok() {
            let _ = std::fs::write(dir.join(name), data);
        }
    }
}

pub fn set_unsaved(_unsaved: bool) {}

pub fn claim_keys(_bound: Vec<(egui::Modifiers, egui::Key)>, _alt_menus: bool) {}

pub fn refresh_live() {}

fn doc_key(id: &str) -> String {
    format!("{RECOVERY_PREFIX}{id}.doc")
}

fn meta_key(id: &str) -> String {
    format!("{RECOVERY_PREFIX}{id}.meta")
}

/// Autosave copies as files, mirroring upstream's browser-storage saver.
pub struct BrowserSaver {
    id: String,
    next_tag: u64,
    done: RefCell<Vec<Outcome>>,
}

impl BrowserSaver {
    pub fn start() -> Result<BrowserSaver, String> {
        storage_dir().ok_or_else(|| "no storage folder".to_string())?;
        let millis = web_time::SystemTime::now()
            .duration_since(web_time::UNIX_EPOCH)
            .map_or(0, |d| d.as_millis());
        let id = format!("android-{millis:x}-{:08x}", std::process::id());
        Ok(BrowserSaver { id, next_tag: 0, done: RefCell::new(Vec::new()) })
    }

    pub fn id(&self) -> &str {
        &self.id
    }

    pub fn write(&mut self, doc: Document, original: Option<&Path>) -> u64 {
        self.next_tag += 1;
        let tag = self.next_tag;
        let meta = RecoveryMeta::describe(&self.id, &doc, original);
        let t = web_time::Instant::now();
        let outcome = match anicraft_engine::format::to_json(&doc) {
            Ok(json) => {
                let serialize_ms = t.elapsed().as_secs_f64() * 1000.0;
                let t = web_time::Instant::now();
                let meta_json = serde_json::to_string(&meta).unwrap_or_default();
                match storage_set(&doc_key(&self.id), &json)
                    .and_then(|()| storage_set(&meta_key(&self.id), &meta_json))
                {
                    Ok(()) => Outcome::Written {
                        tag,
                        stats: WriteStats {
                            bytes: json.len() as u64,
                            serialize_ms,
                            write_ms: t.elapsed().as_secs_f64() * 1000.0,
                        },
                    },
                    Err(error) => Outcome::Failed { tag, error },
                }
            }
            Err(e) => Outcome::Failed { tag, error: e.to_string() },
        };
        self.done.borrow_mut().push(outcome);
        tag
    }

    pub fn clear(&mut self) -> u64 {
        self.next_tag += 1;
        discard(&self.id);
        self.done.borrow_mut().push(Outcome::Cleared { tag: self.next_tag });
        self.next_tag
    }

    pub fn poll(&self) -> Vec<Outcome> {
        std::mem::take(&mut *self.done.borrow_mut())
    }

    pub fn finish(mut self, last: Option<(Document, Option<PathBuf>)>) -> Vec<Outcome> {
        match last {
            Some((doc, original)) => self.write(doc, original.as_deref()),
            None => self.clear(),
        };
        self.poll()
    }
}

/// Recovery copies left behind, newest first, not `own`.
pub fn scan(own: Option<&str>) -> Option<Vec<Entry>> {
    let mut found: Vec<Entry> = storage_keys()
        .iter()
        .filter_map(|k| k.strip_prefix(RECOVERY_PREFIX)?.strip_suffix(".meta"))
        .filter(|id| anicraft_engine::recovery::valid_id(id) && Some(*id) != own)
        .filter_map(|id| {
            let meta = serde_json::from_str::<RecoveryMeta>(&storage_get(&meta_key(id))?).ok()?;
            let bytes = storage_get(&doc_key(id))?.len() as u64;
            Some(Entry { session: id.to_string(), document: PathBuf::new(), meta, bytes })
        })
        .collect();
    found.sort_by_key(|e| std::cmp::Reverse(e.meta.saved_at));
    Some(found)
}

pub fn load(id: &str) -> Option<(String, RecoveryMeta)> {
    let meta = serde_json::from_str::<RecoveryMeta>(&storage_get(&meta_key(id))?).ok()?;
    Some((storage_get(&doc_key(id))?, meta))
}

pub fn discard(id: &str) {
    storage_remove(&meta_key(id));
    storage_remove(&doc_key(id));
}

/// The bundled guide pages have no Android viewer in the pilot.
pub fn open_page(_url: &str) -> Result<(), String> {
    Err("the user guide is not available in this Android build yet".to_string())
}
