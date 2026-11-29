//! Quiesced, local directory backups of the v1 engagement layout.
use crate::store::{inspect_closed, install_new, lock_engagement, locked_root};
use anyhow::{Context, Result, ensure};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::{self, File, OpenOptions},
    io::{Read, Write},
    os::unix::fs::OpenOptionsExt,
    path::{Path, PathBuf},
};

const FORMAT: &str = "tinybrain.backup.v1";
const MANIFEST: &str = "manifest.json";
const MAX_MANIFEST: u64 = 16 * 1024 * 1024;
const MAX_FILES: usize = 50_000;
type Files = BTreeMap<String, String>;

fn regular(path: &Path) -> Result<File> {
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)?;
    ensure!(file.metadata()?.is_file(), "expected a regular file");
    Ok(file)
}

/// Hash actual file names from directory enumeration. Manifest strings never
/// become paths. The optional destination is a private empty staging tree.
fn inventory(root: &Path, destination: Option<&Path>) -> Result<Files> {
    let mut pending = vec![PathBuf::from("engagement")];
    let mut files = Files::new();
    let mut directories = 0;
    while let Some(relative) = pending.pop() {
        let source = root.join(&relative);
        let metadata = source.symlink_metadata()?;
        let target = destination.map(|dir| dir.join(&relative));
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
        let mut buffer = [0u8; 65536];
        loop {
            let length = input.read(&mut buffer)?;
            if length == 0 {
                break;
            }
            digest.update(&buffer[..length]);
            if let Some(ref mut file) = output {
                file.write_all(&buffer[..length])?;
            }
        }
        if let Some(file) = output {
            file.sync_all()?;
        }
        let hash = digest
            .finalize()
            .iter()
            .map(|byte| format!("{byte:02x}"))
            .collect();
        files.insert(
            relative
                .to_str()
                .context("unsupported backup filename")?
                .to_owned(),
            hash,
        );
    }
    ensure!(!files.is_empty(), "empty backup");
    Ok(files)
}

fn new_stage(source: &Path, destination: &Path) -> Result<tempfile::TempDir> {
    ensure!(!destination.try_exists()?, "destination already exists");
    let parent = destination
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    ensure!(
        !parent.canonicalize()?.starts_with(source.canonicalize()?),
        "destination must be outside the source"
    );
    Ok(tempfile::Builder::new()
        .prefix(".tinybrain-copy-")
        .tempdir_in(parent)?)
}

fn publish(stage: tempfile::TempDir, destination: &Path) -> Result<()> {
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
    install_new(stage.path(), destination)?;
    File::open(
        destination
            .parent()
            .filter(|p| !p.as_os_str().is_empty())
            .unwrap_or(Path::new(".")),
    )?
    .sync_all()
    .context("destination published but parent directory sync failed")
}

fn payload(root: &Path) -> Result<PathBuf> {
    let dir = root.join("payload");
    ensure!(
        dir.symlink_metadata()?.file_type().is_dir(),
        "invalid backup payload directory"
    );
    ensure!(
        fs::read_dir(root)?.count() == 2 && fs::read_dir(&dir)?.count() == 1,
        "unexpected backup entries"
    );
    Ok(dir)
}

fn read_manifest(root: &Path) -> Result<Value> {
    let mut data = Vec::new();
    regular(&root.join(MANIFEST))?
        .take(MAX_MANIFEST + 1)
        .read_to_end(&mut data)?;
    ensure!(
        data.len() as u64 <= MAX_MANIFEST,
        "oversized backup manifest"
    );
    let manifest: Value = serde_json::from_slice(&data)?;
    ensure!(manifest["format"] == FORMAT, "unsupported backup format");
    Ok(manifest)
}

fn compare_manifest(manifest: &Value, files: &Files) -> Result<()> {
    ensure!(
        manifest["files"] == serde_json::to_value(files)?,
        "backup file set or SHA-256 mismatch"
    );
    Ok(())
}

pub async fn create(source: &Path, destination: &Path) -> Result<Value> {
    let guard = lock_engagement(source, true)?;
    let root = locked_root(&guard);
    ensure!(
        fs::read_dir(&root)?.count() == 1,
        "engagement contains additional files; cannot make a complete backup"
    );
    let stage = new_stage(&root, destination)?;
    let id = inspect_closed(&root).await?;
    let dest = stage.path().join("payload");
    fs::create_dir(&dest)?;
    let files = inventory(&root, Some(&dest))?;
    ensure!(
        files == inventory(&dest, None)?,
        "copied backup failed verification"
    );
    let manifest = json!({"format":FORMAT,"engagement_id":id,"files":files});
    let data = serde_json::to_vec_pretty(&manifest)?;
    ensure!(
        data.len() as u64 <= MAX_MANIFEST,
        "backup manifest exceeds supported size"
    );
    let mut file = File::create_new(stage.path().join(MANIFEST))?;
    file.write_all(&data)?;
    file.sync_all()?;
    publish(stage, destination)?;
    Ok(json!({"engagement_id":id,"files":files.len(),"format":FORMAT}))
}

pub fn verify(source: &Path) -> Result<Value> {
    let guard = lock_engagement(source, false)?;
    let root = locked_root(&guard);
    let manifest = read_manifest(&root)?;
    let data = payload(&root)?;
    let files = inventory(&data, None)?;
    compare_manifest(&manifest, &files)?;
    // Even a Helix reader may update storage bookkeeping. Keep verification
    // byte-preserving and open only the new staged copy during restore.
    let id = manifest["engagement_id"]
        .as_str()
        .context("missing backup identity")?;
    uuid::Uuid::parse_str(id).context("invalid backup identity")?;
    Ok(json!({"engagement_id":id,"files":files.len(),"format":FORMAT}))
}

pub async fn restore(source: &Path, destination: &Path) -> Result<Value> {
    let guard = lock_engagement(source, false)?;
    let root = locked_root(&guard);
    let stage = new_stage(&root, destination)?;
    let manifest = read_manifest(&root)?;
    let files = inventory(&payload(&root)?, Some(stage.path()))?;
    compare_manifest(&manifest, &files)?;
    compare_manifest(&manifest, &inventory(stage.path(), None)?)?;
    let id = inspect_closed(stage.path()).await?;
    ensure!(
        manifest["engagement_id"] == id,
        "restored identity mismatch"
    );
    publish(stage, destination)?;
    Ok(json!({"engagement_id":id,"files":files.len(),"format":FORMAT}))
}
