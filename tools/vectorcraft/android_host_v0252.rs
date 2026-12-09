//! Android SAF transport for the v0.25.2 Craft host. No legacy desktop picker.
use super::{AndroidFileBridge, PickState, PickReply, mime_for_extension, mime_for_name, write_mobile};
use craft::host::{FileError, Files, PendingPick, PickId, PickKind, PickRequest, Picked, WriteIntent};
use std::{collections::{HashMap, VecDeque}, path::{Path, PathBuf}, sync::{Arc, Mutex, mpsc::{self, Receiver, TryRecvError}}};

struct Ticket {
    id: PickId,
    request: PickRequest,
    bytes: Option<Vec<u8>>,
}

enum Progress {
    Picking(Receiver<PickReply>),
    Writing(Receiver<Picked>),
}

struct Active {
    ticket: Ticket,
    progress: Progress,
    forgotten: bool,
}

#[derive(Default)]
struct Queue {
    waiting: VecDeque<Ticket>,
    active: Option<Active>,
    answers: HashMap<PickId, Picked>,
    folders: HashMap<String, PathBuf>,
}

pub(crate) struct AndroidHostFiles {
    bridge: AndroidFileBridge,
    transport: Arc<PickState>,
    queue: Mutex<Queue>,
}

impl AndroidHostFiles {
    pub(crate) fn new(bridge: AndroidFileBridge, transport: Arc<PickState>) -> Self {
        Self { bridge, transport, queue: Mutex::new(Queue::default()) }
    }

    fn queue(&self) -> std::sync::MutexGuard<'_, Queue> {
        self.queue.lock().unwrap_or_else(|e| e.into_inner())
    }

    fn enqueue(&self, request: PickRequest, bytes: Option<Vec<u8>>) -> PickId {
        let id = PickId(self.transport.next_id());
        self.queue().waiting.push_back(Ticket { id, request, bytes });
        id
    }

    fn launch(&self, ticket: &Ticket) -> Result<Receiver<PickReply>, String> {
        let request = &ticket.request;
        if request.kind == PickKind::Folder {
            return Err("Generic folder picking is not supported by this Android SAF bridge".into());
        }
        let (tx, rx) = mpsc::channel();
        let id = ticket.id.0;
        self.transport.insert(id, tx);
        let result = match request.kind {
            PickKind::Open | PickKind::OpenMany => self.bridge.request_open(
                id, request.kind == PickKind::OpenMany, &open_mime(request)),
            PickKind::Save => {
                let name = suggested_name(request);
                // Only a deferred document save can choose a different encoder.
                // Already-encoded bytes (exports/assets) must keep their original format.
                let choices = if ticket.bytes.is_none() { save_format_choices(request) } else { String::new() };
                if choices.is_empty() {
                    self.bridge.request_save(id, &name, &mime_for_name(&name))
                } else {
                    self.bridge.request_save_formats(id, &name, &choices)
                }
            }
            PickKind::Folder => unreachable!(),
        };
        if let Err(error) = result {
            self.transport.remove(id);
            return Err(error);
        }
        Ok(rx)
    }

    /// Called once per Android logic frame, after the existing Java result poll.
    /// A forgotten active picker still occupies the slot until Android answers.
    /// Saved bytes are committed off the UI thread; no success before SAF commits.
    pub(crate) fn pump(&self, ctx: &egui::Context) {
        let mut q = self.queue();
        if let Some(mut active) = q.active.take() {
            let answer = match &active.progress {
                Progress::Picking(rx) => match rx.try_recv() {
                    Ok(Ok(paths)) => {
                        let picked = picked_paths(&active.ticket.request, paths, active.ticket.bytes.is_none());
                        if !active.forgotten {
                            if let (Picked::Saved { path, .. }, Some(bytes)) = (&picked, active.ticket.bytes.take()) {
                                let path = path.clone();
                                let bridge = self.bridge.clone_for_services();
                                let (tx, rx) = mpsc::channel();
                                let wake = ctx.clone();
                                let job = std::thread::Builder::new().name("vc-saf-save".into()).spawn(move || {
                                    let result = match path.to_str() {
                                        Some(path_str) => write_mobile(&bridge, path_str, &bytes),
                                        None => Err("Android save path is not UTF-8".into()),
                                    };
                                    let _ = tx.send(match result {
                                        Ok(()) => Picked::Saved { path, file_type: None },
                                        Err(error) => Picked::Failed(error),
                                    });
                                    wake.request_repaint();
                                });
                                match job {
                                    Ok(_) => {
                                        active.progress = Progress::Writing(rx);
                                        q.active = Some(active);
                                        ctx.request_repaint_after(std::time::Duration::from_millis(150));
                                        return;
                                    }
                                    Err(error) => Some(Picked::Failed(error.to_string())),
                                }
                            } else {
                                Some(picked)
                            }
                        } else {
                            Some(Picked::Cancelled)
                        }
                    }
                    Ok(Err(error)) => Some(Picked::Unavailable(error)),
                    Err(TryRecvError::Disconnected) => Some(Picked::Unavailable("Android picker disconnected".into())),
                    Err(TryRecvError::Empty) => None,
                },
                Progress::Writing(rx) => match rx.try_recv() {
                    Ok(picked) => Some(picked),
                    Err(TryRecvError::Disconnected) => Some(Picked::Failed("Android save worker disconnected".into())),
                    Err(TryRecvError::Empty) => None,
                },
            };
            if let Some(answer) = answer {
                if !active.forgotten {
                    if let Some(path) = answer.first_path() {
                        if let Some(folder) = path.parent() {
                            q.folders.insert(active.ticket.request.purpose.clone(), folder.to_path_buf());
                        }
                    }
                    q.answers.insert(active.ticket.id, answer);
                }
                ctx.request_repaint();
            } else {
                q.active = Some(active);
            }
        }
        if q.active.is_none() {
            if let Some(ticket) = q.waiting.pop_front() {
                match self.launch(&ticket) {
                    Ok(rx) => q.active = Some(Active { ticket, progress: Progress::Picking(rx), forgotten: false }),
                    Err(error) => {
                        q.answers.insert(ticket.id, Picked::Unavailable(error));
                        ctx.request_repaint();
                    }
                }
            }
        }
        if q.active.is_some() || !q.waiting.is_empty() {
            ctx.request_repaint_after(std::time::Duration::from_millis(150));
        }
    }
}

fn open_mime(request: &PickRequest) -> String {
    let mut mimes = request.filters.iter().flat_map(|f| f.extensions.iter()).map(|e| mime_for_extension(e));
    let Some(first) = mimes.next() else { return "*/*".into() };
    if mimes.all(|mime| mime == first) { first } else { "*/*".into() }
}

// The upstream SaveFlow supplies one filter per writable document format,
// with the current format first. The JNI payload is a line per extension/label.
fn save_format_choices(request: &PickRequest) -> String {
    if !matches!(request.purpose.as_str(), "document" | "template") || request.filters.len() < 2 {
        return String::new();
    }
    let mut choices = Vec::new();
    for filter in &request.filters {
        let Some(ext) = filter.extensions.first() else { return String::new() };
        if ext.is_empty() || !ext.bytes().all(|b| b.is_ascii_alphanumeric()) {
            return String::new();
        }
        let label = filter.name.replace(['\n', '\r', '\t'], " ");
        choices.push(format!("{ext}\t{label}"));
    }
    choices.join("\n")
}

fn suggested_name(request: &PickRequest) -> String {
    let name = request.file_name.as_deref().and_then(|name| Path::new(name).file_name())
        .and_then(|name| name.to_str()).filter(|name| !name.trim().is_empty()).unwrap_or("Untitled");
    let mut name = PathBuf::from(name);
    if name.extension().is_none() {
        if let Some(ext) = request.suggested_extension.as_deref().filter(|e| !e.is_empty()) {
            name.set_extension(ext);
        }
    }
    name.to_string_lossy().into_owned()
}

fn picked_paths(request: &PickRequest, paths: Vec<String>, choose_format: bool) -> Picked {
    let mut paths = paths.into_iter().filter(|p| !p.is_empty()).map(PathBuf::from);
    let Some(first) = paths.next() else { return Picked::Cancelled };
    match request.kind {
        // SAF already selected the URI. Do not rename the staged path or
        // append an extension afterwards: that would lose the URI mapping.
        PickKind::Save => {
            // Preserve the exact staging path/URI mapping. Returning the matching
            // filter index lets upstream select its actual document encoder.
            let file_type = if !choose_format || save_format_choices(request).is_empty() {
                None
            } else {
                let ext = first.extension().and_then(|e| e.to_str()).unwrap_or("");
                match request.filters.iter().position(|f| f.extensions.iter().any(|e| e.eq_ignore_ascii_case(ext))) {
                    Some(index) => Some(index),
                    None => return Picked::Failed("Android returned a filename outside the supported save formats".into()),
                }
            };
            Picked::Saved { path: first, file_type }
        },
        PickKind::Open => Picked::Paths(vec![first]),
        PickKind::OpenMany => Picked::Paths(std::iter::once(first).chain(paths).collect()),
        PickKind::Folder => Picked::Unavailable("Folder selection is not available".into()),
    }
}

impl Files for AndroidHostFiles {
    fn pick(&self, request: PickRequest) -> PickId { self.enqueue(request, None) }
    fn take_answer(&self, id: PickId) -> Option<Picked> { self.queue().answers.remove(&id) }
    fn forget(&self, id: PickId) {
        let mut q = self.queue();
        q.waiting.retain(|ticket| ticket.id != id);
        q.answers.remove(&id);
        if let Some(active) = q.active.as_mut().filter(|active| active.ticket.id == id) {
            active.forgotten = true;
        }
    }
    fn pending_pick(&self) -> Option<PendingPick> {
        let q = self.queue();
        if let Some(active) = &q.active {
            return Some(PendingPick { request: active.ticket.request.clone(), sheet: true });
        }
        q.waiting.front().map(|ticket| PendingPick { request: ticket.request.clone(), sheet: true })
    }
    fn read(&self, path: &Path) -> Result<Vec<u8>, FileError> {
        std::fs::read(path).map_err(|error| FileError::Other(format!("Could not read {}: {error}", path.display())))
    }
    fn write(&self, path: &Path, bytes: &[u8], _intent: WriteIntent) -> Result<bool, FileError> {
        let path = path.to_str().ok_or_else(|| FileError::Other("Android save path is not UTF-8".into()))?;
        write_mobile(&self.bridge, path, bytes).map(|()| false).map_err(FileError::Other)
    }
    fn exists(&self, path: &Path) -> bool { path.exists() }
    fn last_folder(&self, purpose: &str) -> Option<PathBuf> { self.queue().folders.get(purpose).cloned() }
    fn save(&self, request: PickRequest, bytes: Vec<u8>) -> PickId { self.enqueue(request, Some(bytes)) }
    fn can_pick(&self) -> bool { true }
    fn browser_saves(&self) -> bool { false }
}
