//! Compiles and executes the actual AndroidHostFiles module with stand-ins for
//! the pinned Craft Files API and the Java SAF transport. Not a JNI/device test.
extern crate self as craft;
extern crate self as egui;

use std::{collections::HashMap, path::{Path, PathBuf}, sync::{Arc, Mutex, atomic::{AtomicU64, Ordering}, mpsc::Sender}, time::Duration};

#[derive(Clone, Default)]
pub struct Context;
impl Context {
    pub fn request_repaint(&self) {}
    pub fn request_repaint_after(&self, _: Duration) {}
}

pub mod host {
    use super::*;
    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    pub enum PickKind { Open, OpenMany, Folder, Save }
    #[derive(Clone, Debug, PartialEq, Eq)]
    pub struct FileFilter { pub name: String, pub extensions: Vec<String> }
    #[derive(Clone, Debug, PartialEq, Eq)]
    pub struct PickRequest {
        pub kind: PickKind,
        pub purpose: String,
        pub filters: Vec<FileFilter>,
        pub file_name: Option<String>,
        pub suggested_extension: Option<String>,
    }
    #[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
    pub struct PickId(pub u64);
    #[derive(Clone, Debug, PartialEq, Eq)]
    pub enum Picked {
        Cancelled,
        Paths(Vec<PathBuf>),
        Saved { path: PathBuf, file_type: Option<usize> },
        Unavailable(String),
        Failed(String),
    }
    impl Picked {
        pub fn first_path(&self) -> Option<PathBuf> {
            match self {
                Self::Paths(p) => p.first().cloned(),
                Self::Saved { path, .. } => Some(path.clone()),
                _ => None,
            }
        }
    }
    #[derive(Clone, Debug, PartialEq, Eq)]
    pub struct PendingPick { pub request: PickRequest, pub sheet: bool }
    pub enum WriteIntent { Save, SaveAs }
    #[derive(Debug)]
    pub enum FileError { Other(String) }
    pub trait Files: Send + Sync {
        fn pick(&self, request: PickRequest) -> PickId;
        fn take_answer(&self, id: PickId) -> Option<Picked>;
        fn forget(&self, id: PickId);
        fn pending_pick(&self) -> Option<PendingPick>;
        fn read(&self, path: &Path) -> Result<Vec<u8>, FileError>;
        fn write(&self, path: &Path, bytes: &[u8], intent: WriteIntent) -> Result<bool, FileError>;
        fn exists(&self, path: &Path) -> bool;
        fn last_folder(&self, purpose: &str) -> Option<PathBuf>;
        fn save(&self, request: PickRequest, bytes: Vec<u8>) -> PickId;
        fn can_pick(&self) -> bool;
        fn browser_saves(&self) -> bool;
    }
}
type PickReply = Result<Vec<String>, String>;
#[derive(Default)]
struct PickState {
    next: AtomicU64,
    senders: Mutex<HashMap<u64, Sender<PickReply>>>,
}
impl PickState {
    fn next_id(&self) -> u64 { self.next.fetch_add(1, Ordering::Relaxed) + 1 }
    fn insert(&self, id: u64, tx: Sender<PickReply>) { self.senders.lock().unwrap().insert(id, tx); }
    fn remove(&self, id: u64) -> Option<Sender<PickReply>> { self.senders.lock().unwrap().remove(&id) }
    fn reply(&self, id: u64, answer: PickReply) { self.remove(id).unwrap().send(answer).unwrap(); }
}

#[derive(Default)]
struct FakeBridge {
    launched: Vec<(u64, String, String)>,
    written: Vec<(String, Vec<u8>)>,
    fail_write: bool,
}
#[derive(Clone, Default)]
struct AndroidFileBridge(Arc<Mutex<FakeBridge>>);
impl AndroidFileBridge {
    fn clone_for_services(&self) -> Self { self.clone() }
    fn request_open(&self, id: u64, multiple: bool, mime: &str) -> Result<(), String> {
        self.0.lock().unwrap().launched.push((id, if multiple {"many"} else {"open"}.into(), mime.into()));
        Ok(())
    }
    fn request_save_formats(&self, id: u64, name: &str, choices: &str) -> Result<(), String> {
        self.0.lock().unwrap().launched.push((id, name.into(), choices.into()));
        Ok(())
    }
    fn request_save(&self, id: u64, name: &str, mime: &str) -> Result<(), String> {
        self.0.lock().unwrap().launched.push((id, name.into(), mime.into()));
        Ok(())
    }
}
fn mime_for_extension(ext: &str) -> String {
    match ext { "png" => "image/png", "svg" => "image/svg+xml", _ => "*/*" }.into()
}
fn mime_for_name(name: &str) -> String { mime_for_extension(Path::new(name).extension().and_then(|e| e.to_str()).unwrap_or("")) }
fn write_mobile(bridge: &AndroidFileBridge, path: &str, bytes: &[u8]) -> Result<(), String> {
    let mut state = bridge.0.lock().unwrap();
    if state.fail_write { return Err("SAF commit rejected".into()) }
    state.written.push((path.into(), bytes.to_vec()));
    Ok(())
}

#[path = "android_host_v0252.rs"]
mod android_host_v0252;

#[cfg(test)]
mod tests {
    use super::*;
    use host::*;
    use android_host_v0252::AndroidHostFiles;

    fn request(kind: PickKind) -> PickRequest {
        PickRequest { kind, purpose: "doc".into(), filters: vec![], file_name: None, suggested_extension: None }
    }
    fn setup() -> (AndroidHostFiles, Arc<PickState>, AndroidFileBridge, Context) {
        let transport = Arc::new(PickState::default());
        let bridge = AndroidFileBridge::default();
        (AndroidHostFiles::new(bridge.clone(), transport.clone()), transport, bridge, Context)
    }

    #[test]
    fn one_picker_at_a_time_and_cancel_is_distinct_from_error() {
        let (files, transport, bridge, ctx) = setup();
        let a = files.pick(request(PickKind::Open));
        let b = files.pick(request(PickKind::OpenMany));
        assert!(files.pending_pick().is_some());
        files.pump(&ctx);
        assert_eq!(bridge.0.lock().unwrap().launched.len(), 1);
        assert!(files.take_answer(a).is_none());
        transport.reply(a.0, Ok(vec![]));
        files.pump(&ctx);
        assert_eq!(files.take_answer(a), Some(Picked::Cancelled));
        assert_eq!(bridge.0.lock().unwrap().launched.len(), 2);
        transport.reply(b.0, Err("picker failed".into()));
        files.pump(&ctx);
        assert_eq!(files.take_answer(b), Some(Picked::Unavailable("picker failed".into())));
        assert!(files.pending_pick().is_none());
    }

    #[test]
    fn forgotten_active_picker_cannot_overlap_the_next_one() {
        let (files, transport, bridge, ctx) = setup();
        let a = files.pick(request(PickKind::Open));
        let b = files.pick(request(PickKind::Open));
        files.pump(&ctx);
        files.forget(a);
        files.pump(&ctx);
        assert_eq!(bridge.0.lock().unwrap().launched.len(), 1);
        transport.reply(a.0, Ok(vec!["/staged/ignored.svg".into()]));
        files.pump(&ctx);
        assert!(files.take_answer(a).is_none());
        assert_eq!(bridge.0.lock().unwrap().launched.len(), 2);
        transport.reply(b.0, Ok(vec!["/staged/kept.svg".into()]));
        files.pump(&ctx);
        assert_eq!(files.take_answer(b), Some(Picked::Paths(vec!["/staged/kept.svg".into()])));
    }

    #[test]
    fn save_path_is_preserved_and_success_requires_a_commit() {
        let (files, transport, bridge, ctx) = setup();
        let mut req = request(PickKind::Save);
        req.file_name = Some("Poster".into());
        req.suggested_extension = Some("svg".into());
        let ticket = files.save(req, vec![1, 2, 3]);
        files.pump(&ctx);
        assert_eq!(bridge.0.lock().unwrap().launched[0].1, "Poster.svg");
        transport.reply(ticket.0, Ok(vec!["/staged/actual-name.svg".into()]));
        files.pump(&ctx);
        let mut answer = None;
        for _ in 0..100 {
            files.pump(&ctx);
            answer = files.take_answer(ticket);
            if answer.is_some() { break; }
            std::thread::sleep(Duration::from_millis(2));
        }
        assert_eq!(answer, Some(Picked::Saved { path: "/staged/actual-name.svg".into(), file_type: None }));
        assert_eq!(bridge.0.lock().unwrap().written, vec![("/staged/actual-name.svg".into(), vec![1, 2, 3])]);
    }

    #[test]
    fn document_save_format_choice_preserves_saf_path_and_filter_index() {
        let (files, transport, bridge, ctx) = setup();
        let mut req = request(PickKind::Save);
        req.purpose = "document".into();
        req.file_name = Some("Poster.svg".into());
        req.filters = vec![
            FileFilter { name: "SVG".into(), extensions: vec!["svg".into()] },
            FileFilter { name: "VectorCraft".into(), extensions: vec!["vectorcraft".into()] },
        ];
        let ticket = files.pick(req.clone());
        files.pump(&ctx);
        assert_eq!(bridge.0.lock().unwrap().launched[0].2, "svg\tSVG\nvectorcraft\tVectorCraft");
        transport.reply(ticket.0, Ok(vec!["/staged/Poster (2).vectorcraft".into()]));
        files.pump(&ctx);
        assert_eq!(files.take_answer(ticket), Some(Picked::Saved { path: "/staged/Poster (2).vectorcraft".into(), file_type: Some(1) }));
        let bad = files.pick(req.clone());
        files.pump(&ctx);
        transport.reply(bad.0, Ok(vec!["/staged/Poster.png".into()]));
        files.pump(&ctx);
        assert!(matches!(files.take_answer(bad), Some(Picked::Failed(_))));
        let cancelled = files.pick(req.clone());
        files.pump(&ctx);
        transport.reply(cancelled.0, Ok(vec![]));
        files.pump(&ctx);
        assert_eq!(files.take_answer(cancelled), Some(Picked::Cancelled));
        let encoded = files.save(req, vec![1]);
        files.pump(&ctx);
        assert_eq!(bridge.0.lock().unwrap().launched.last().unwrap().2, "image/svg+xml");
        transport.reply(encoded.0, Ok(vec![]));
        files.pump(&ctx);
        assert_eq!(files.take_answer(encoded), Some(Picked::Cancelled));
    }

    #[test]
    fn save_failure_does_not_report_saved() {
        let (files, transport, bridge, ctx) = setup();
        bridge.0.lock().unwrap().fail_write = true;
        let ticket = files.save(request(PickKind::Save), vec![1]);
        files.pump(&ctx);
        transport.reply(ticket.0, Ok(vec!["/staged/a.svg".into()]));
        let mut answer = None;
        for _ in 0..100 {
            files.pump(&ctx);
            answer = files.take_answer(ticket);
            if answer.is_some() { break; }
            std::thread::sleep(Duration::from_millis(2));
        }
        assert_eq!(answer, Some(Picked::Failed("SAF commit rejected".into())));
        assert!(bridge.0.lock().unwrap().written.is_empty());
    }

    #[test]
    fn multiple_file_filters_and_paths_are_preserved() {
        let (files, transport, bridge, ctx) = setup();
        let mut req = request(PickKind::OpenMany);
        req.filters = vec![FileFilter { name: "Images".into(), extensions: vec!["svg".into(), "png".into()] }];
        let ticket = files.pick(req);
        files.pump(&ctx);
        assert_eq!(bridge.0.lock().unwrap().launched[0].2, "*/*");
        transport.reply(ticket.0, Ok(vec!["/staged/a.svg".into(), "/staged/b.png".into()]));
        files.pump(&ctx);
        assert_eq!(files.take_answer(ticket), Some(Picked::Paths(vec!["/staged/a.svg".into(), "/staged/b.png".into()])));
    }
}
