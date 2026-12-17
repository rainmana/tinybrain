//! Quiesced, local directory backups of the v1 engagement layout.
use crate::{
    artifacts,
    migration::files::{ARTIFACTS, is_digest, recorded_binding, set_digest},
    platform::{self, install_new, lock_engagement, locked_root, regular},
    store,
};
use anyhow::{Context, Result, ensure};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::{self, File},
    io::{Read, Write},
    path::{Path, PathBuf},
    sync::mpsc,
    thread,
};

const FORMAT: &str = "tinybrain.backup.v1";
const WITH_ARTIFACTS: &str = "tinybrain.backup.v2";
const WITH_NATIVE: &str = "tinybrain.backup.v3";
const MANIFEST: &str = "manifest.json";
const MAX_MANIFEST: u64 = 16 * 1024 * 1024;
const MAX_FILES: usize = 50_000;
type Files = BTreeMap<String, String>;

/// Classify only enumerated, hashed files. A table in `compacted` may
/// contain live data or belong to a checkpoint. Never infer reclaimable bytes.
#[derive(Default)]
struct Storage {
    payload_bytes: u64,
    components: BTreeMap<&'static str, Component>,
}

#[derive(Default, serde::Serialize)]
struct Component {
    files: usize,
    bytes: u64,
}

impl Storage {
    fn record(&mut self, relative: &Path, bytes: u64) -> Result<()> {
        let group = if relative.starts_with(artifacts::DIR) {
            "originals"
        } else if relative.starts_with(ARTIFACTS) {
            "imported_artifacts"
        } else {
            match relative.iter().nth(1).and_then(|name| name.to_str()) {
                Some("compacted") => "compacted",
                Some("compactions") => "compactions",
                Some("manifest") => "manifest",
                Some("wal") => "wal",
                Some("fts") => "fts",
                _ => "other_engine",
            }
        };
        self.payload_bytes = self
            .payload_bytes
            .checked_add(bytes)
            .context("backup size overflow")?;
        let component = self.components.entry(group).or_default();
        component.files += 1;
        component.bytes += bytes;
        Ok(())
    }

    fn report(&self, files: usize, manifest_bytes: u64) -> Result<Value> {
        Ok(json!({
            "components": self.components,
            "payload_bytes": self.payload_bytes,
            "manifest_bytes": manifest_bytes,
            "total_bytes": self.payload_bytes.checked_add(manifest_bytes).context("backup size overflow")?,
            "remaining_files": MAX_FILES - files,
            "remaining_manifest_bytes": MAX_MANIFEST - manifest_bytes
        }))
    }
}

fn inventory(root: &Path, storage: Option<&mut Storage>) -> Result<Files> {
    walk(root, None, storage, |_| unreachable!())
}

/// Keep traversal, opening and hashing on the calling thread. Only hand off
/// already-written handles. One queued file per worker bounds open descriptors.
fn copy_payload(root: &Path, dest: &Path) -> Result<Files> {
    thread::scope(|scope| {
        let mut queues = Vec::new();
        let mut workers = Vec::new();
        for _ in 0..4 {
            let (tx, rx) = mpsc::sync_channel::<File>(1);
            workers.push(thread::Builder::new().spawn_scoped(scope, move || {
                for file in rx {
                    file.sync_all()?;
                }
                Ok::<_, std::io::Error>(())
            })?);
            queues.push(tx);
        }
        let mut round_robin = queues.iter().cycle();
        let result = walk(root, Some(dest), None, |file| {
            round_robin
                .next()
                .unwrap()
                .send(file)
                .context("backup sync worker stopped")
        });
        // Drain and join on failure too. Report a sync error before a secondary
        // channel error. Verification and publication can only follow success.
        drop(queues);
        for worker in workers {
            worker
                .join()
                .map_err(|_| anyhow::anyhow!("backup sync worker panicked"))??;
        }
        result
    })
}

/// Hash actual file names from directory enumeration. Manifest strings never
/// become paths. The optional destination is a private empty staging tree.
fn walk(
    root: &Path,
    destination: Option<&Path>,
    mut storage: Option<&mut Storage>,
    mut sync: impl FnMut(File) -> Result<()>,
) -> Result<Files> {
    let mut buffer = [0u8; 65536];
    let mut pending = vec![PathBuf::from("engagement")];
    for entry in fs::read_dir(root)? {
        let entry = entry?;
        if entry.file_name() == ARTIFACTS || entry.file_name() == artifacts::DIR {
            let meta = entry.path().symlink_metadata()?;
            ensure!(
                meta.is_dir() && !platform::is_link(&meta),
                "invalid artifact directory"
            );
            pending.push(PathBuf::from(entry.file_name()));
        } else {
            ensure!(
                entry.file_name() == "engagement",
                "unexpected additional files in engagement"
            );
        }
    }
    let mut files = Files::new();
    let mut directories = 0;
    while let Some(relative) = pending.pop() {
        let source = root.join(&relative);
        let metadata = source.symlink_metadata()?;
        let target = destination.map(|dir| dir.join(&relative));
        ensure!(
            !platform::is_link(&metadata),
            "backup contains a link or special file"
        );
        let artifact = relative
            .strip_prefix(ARTIFACTS)
            .or_else(|_| relative.strip_prefix(artifacts::DIR))
            .ok()
            .filter(|p| !p.as_os_str().is_empty());
        if let Some(name) = artifact {
            ensure!(
                name.to_str().is_some_and(is_digest) && metadata.is_file(),
                "unexpected artifact file"
            );
        }
        if metadata.is_dir() {
            directories += 1;
            ensure!(directories <= MAX_FILES, "backup directory limit exceeded");
            if let Some(ref path) = target {
                fs::create_dir(path)?;
            }
            for entry in fs::read_dir(source)? {
                ensure!(pending.len() < MAX_FILES, "backup entry limit exceeded");
                pending.push(relative.join(entry?.file_name()));
            }
            continue;
        }
        ensure!(metadata.is_file(), "backup contains a link or special file");
        ensure!(files.len() < MAX_FILES, "backup file limit exceeded");
        let mut input = regular(&source)?;
        let mut output = target.map(File::create_new).transpose()?;
        let mut digest = Sha256::new();
        let mut bytes = 0u64;
        loop {
            let length = input.read(&mut buffer)?;
            if length == 0 {
                break;
            }
            bytes += length as u64;
            digest.update(&buffer[..length]);
            if let Some(ref mut file) = output {
                file.write_all(&buffer[..length])?;
            }
        }
        if let Some(file) = output {
            sync(file)?;
        }
        let hash: String = digest
            .finalize()
            .iter()
            .map(|byte| format!("{byte:02x}"))
            .collect();
        if let Some(name) = artifact {
            ensure!(
                name.to_str() == Some(hash.as_str()),
                "artifact SHA-256 mismatch"
            );
        }
        if let Some(stats) = storage.as_deref_mut() {
            stats.record(&relative, bytes)?;
        }
        files.insert(
            relative
                .iter()
                .map(|part| part.to_str().context("unsupported backup filename"))
                .collect::<Result<Vec<_>>>()?
                .join("/"),
            hash,
        );
    }
    ensure!(!files.is_empty(), "empty backup");
    Ok(files)
}

fn new_stage(source: &Path, destination: &Path) -> Result<platform::Stage> {
    ensure!(!destination.try_exists()?, "destination already exists");
    let parent = platform::parent(destination);
    ensure!(
        !parent.canonicalize()?.starts_with(source.canonicalize()?),
        "destination must be outside the source"
    );
    platform::stage(parent, ".tinybrain-copy-")
}

fn publish(stage: platform::Stage, destination: &Path) -> Result<()> {
    #[cfg(unix)]
    {
        // Persist directory entries bottom-up, including empty engine directories.
        let mut dirs = vec![stage.path().to_owned()];
        let mut i = 0;
        while i < dirs.len() {
            for entry in fs::read_dir(&dirs[i])? {
                let entry = entry?;
                if entry.file_type()?.is_dir() {
                    dirs.push(entry.path());
                }
            }
            i += 1;
        }
        for dir in dirs.iter().rev() {
            File::open(dir)?.sync_all()?;
        }
    }
    install_new(stage.path(), destination)
}

fn payload(root: &Path) -> Result<PathBuf> {
    let dir = root.join("payload");
    let meta = dir.symlink_metadata()?;
    ensure!(
        meta.is_dir() && !platform::is_link(&meta),
        "invalid backup payload directory"
    );
    ensure!(
        fs::read_dir(root)?.count() == 2,
        "unexpected backup entries"
    );
    Ok(dir)
}

fn read_manifest(root: &Path) -> Result<(Value, u64)> {
    let mut data = Vec::new();
    regular(&root.join(MANIFEST))?
        .take(MAX_MANIFEST + 1)
        .read_to_end(&mut data)?;
    ensure!(
        data.len() as u64 <= MAX_MANIFEST,
        "oversized backup manifest"
    );
    let manifest: Value = serde_json::from_slice(&data)?;
    ensure!(
        matches!(
            manifest["format"].as_str(),
            Some(FORMAT | WITH_ARTIFACTS | WITH_NATIVE)
        ),
        "unsupported backup format"
    );
    Ok((manifest, data.len() as u64))
}

fn compare_manifest(manifest: &Value, files: &Files) -> Result<()> {
    ensure!(
        manifest["files"] == serde_json::to_value(files)? && manifest["format"] == format(files),
        "backup file set or SHA-256 mismatch"
    );
    Ok(())
}

fn format(files: &Files) -> &'static str {
    if files.keys().any(|key| {
        key.split_once('/')
            .is_some_and(|(dir, _)| dir == artifacts::DIR)
    }) {
        WITH_NATIVE
    } else if files.keys().any(|key| key.starts_with("artifacts/")) {
        WITH_ARTIFACTS
    } else {
        FORMAT
    }
}

struct GraphFiles {
    binding: Option<String>,
    native: BTreeMap<String, u64>,
}

async fn inspect_graph(root: &Path) -> Result<(String, GraphFiles)> {
    store::inspect(root, async |reader, _| {
        Ok(GraphFiles {
            binding: recorded_binding(reader).await?,
            native: artifacts::references(reader).await?,
        })
    })
    .await
}

fn verify_graph_files(root: &Path, files: &Files, graph: GraphFiles) -> Result<()> {
    let GraphFiles {
        binding,
        mut native,
    } = graph;
    for path in files.keys() {
        if let Some((dir, hash)) = path.split_once('/')
            && dir == artifacts::DIR
        {
            let bytes = native
                .remove(hash)
                .context("unreferenced native artifact; run artifact reconcile")?;
            ensure!(
                platform::child_file(&root.join(dir), &[], hash)?
                    .metadata()?
                    .len()
                    == bytes,
                "native artifact size mismatch"
            );
        }
    }
    ensure!(
        native.is_empty(),
        "missing native artifact; run artifact reconcile"
    );
    if let Some(binding) = binding {
        let data: Value = serde_json::from_str(&binding)?;
        ensure!(
            data["blobs"] == set_digest(files.keys().filter_map(|k| k.strip_prefix("artifacts/"))),
            "attachment file set differs from import checkpoint"
        );
    } else {
        ensure!(
            !files.keys().any(|key| key.starts_with("artifacts/")),
            "artifact files without an import checkpoint"
        );
    }
    Ok(())
}

pub async fn create(source: &Path, destination: &Path) -> Result<Value> {
    let guard = lock_engagement(source, true)?;
    let root = locked_root(&guard)?;
    let stage = new_stage(&root, destination)?;
    let (id, graph) = inspect_graph(&root).await?;
    let dest = stage.path().join("payload");
    fs::create_dir(&dest)?;
    let files = copy_payload(&root, &dest)?;
    ensure!(
        files == inventory(&dest, None)?,
        "copied backup failed verification"
    );
    verify_graph_files(&root, &files, graph)?;
    let format = format(&files);
    let manifest = json!({"format":format,"engagement_id":id,"files":files});
    let data = serde_json::to_vec_pretty(&manifest)?;
    ensure!(
        data.len() as u64 <= MAX_MANIFEST,
        "backup manifest exceeds supported size"
    );
    let mut file = File::create_new(stage.path().join(MANIFEST))?;
    file.write_all(&data)?;
    file.sync_all()?;
    drop(file);
    publish(stage, destination)?;
    Ok(json!({"engagement_id":id,"files":files.len(),"format":manifest["format"]}))
}

pub fn verify(source: &Path, storage: bool) -> Result<Value> {
    let guard = lock_engagement(source, false)?;
    let root = locked_root(&guard)?;
    let (manifest, manifest_bytes) = read_manifest(&root)?;
    let data = payload(&root)?;
    let mut stats = storage.then(Storage::default);
    let files = inventory(&data, stats.as_mut())?;
    compare_manifest(&manifest, &files)?;
    // Even a Helix reader may update storage bookkeeping. Keep verification
    // byte-preserving and open only the new staged copy during restore.
    let id = manifest["engagement_id"]
        .as_str()
        .context("missing backup identity")?;
    uuid::Uuid::parse_str(id).context("invalid backup identity")?;
    let mut receipt = json!({"engagement_id":id,"files":files.len(),"format":manifest["format"]});
    if let Some(stats) = stats {
        receipt["storage"] = stats.report(files.len(), manifest_bytes)?;
    }
    Ok(receipt)
}

pub async fn restore(source: &Path, destination: &Path) -> Result<Value> {
    let guard = lock_engagement(source, false)?;
    let root = locked_root(&guard)?;
    let stage = new_stage(&root, destination)?;
    let (manifest, _) = read_manifest(&root)?;
    let files = copy_payload(&payload(&root)?, stage.path())?;
    compare_manifest(&manifest, &files)?;
    compare_manifest(&manifest, &inventory(stage.path(), None)?)?;
    let (id, graph) = inspect_graph(stage.path()).await?;
    verify_graph_files(stage.path(), &files, graph)?;
    ensure!(
        manifest["engagement_id"] == id,
        "restored identity mismatch"
    );
    publish(stage, destination)?;
    Ok(json!({"engagement_id":id,"files":files.len(),"format":manifest["format"]}))
}
