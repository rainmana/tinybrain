//! Quiesced, local directory backups of the v1 engagement layout.
use crate::{
    migration::files::{ARTIFACTS, is_digest, recorded_binding, set_digest},
    platform::{self, install_new, lock_engagement, locked_root, regular},
    store::{self, inspect_closed},
};
use anyhow::{Context, Result, ensure};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::{self, File},
    io::{Read, Write},
    path::{Path, PathBuf},
};

const FORMAT: &str = "tinybrain.backup.v1";
const WITH_ARTIFACTS: &str = "tinybrain.backup.v2";
const MANIFEST: &str = "manifest.json";
const MAX_MANIFEST: u64 = 16 * 1024 * 1024;
const MAX_FILES: usize = 50_000;
type Files = BTreeMap<String, String>;

/// Hash actual file names from directory enumeration. Manifest strings never
/// become paths. The optional destination is a private empty staging tree.
fn inventory(root: &Path, destination: Option<&Path>) -> Result<Files> {
    let mut pending = vec![PathBuf::from("engagement")];
    for entry in fs::read_dir(root)? {
        let entry = entry?;
        if entry.file_name() == ARTIFACTS {
            let meta = entry.path().symlink_metadata()?;
            ensure!(
                meta.is_dir() && !platform::is_link(&meta),
                "invalid artifact directory"
            );
            pending.push(PathBuf::from(ARTIFACTS));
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
    ensure!(
        manifest["format"] == FORMAT || manifest["format"] == WITH_ARTIFACTS,
        "unsupported backup format"
    );
    Ok(manifest)
}

fn compare_manifest(manifest: &Value, files: &Files) -> Result<()> {
    ensure!(
        manifest["files"] == serde_json::to_value(files)? && manifest["format"] == format(files),
        "backup file set or SHA-256 mismatch"
    );
    Ok(())
}

fn format(files: &Files) -> &'static str {
    if files.keys().any(|key| key.starts_with("artifacts/")) {
        WITH_ARTIFACTS
    } else {
        FORMAT
    }
}

async fn verify_graph_files(root: &Path, files: &Files) -> Result<()> {
    let reader = helix_db::Client::open_reader(store::disk(root)).await?;
    let result = recorded_binding(&reader).await;
    let binding = store::close_after(reader, result).await?;
    if let Some(binding) = binding {
        let data: Value = serde_json::from_str(&binding)?;
        ensure!(
            data["blobs"] == set_digest(files.keys().filter_map(|k| k.strip_prefix("artifacts/"))),
            "attachment file set differs from import checkpoint"
        );
    } else {
        ensure!(
            format(files) == FORMAT,
            "artifact files without an import checkpoint"
        );
    }
    Ok(())
}

pub async fn create(source: &Path, destination: &Path) -> Result<Value> {
    let guard = lock_engagement(source, true)?;
    let root = locked_root(&guard)?;
    let stage = new_stage(&root, destination)?;
    let id = inspect_closed(&root).await?;
    let dest = stage.path().join("payload");
    fs::create_dir(&dest)?;
    let files = inventory(&root, Some(&dest))?;
    ensure!(
        files == inventory(&dest, None)?,
        "copied backup failed verification"
    );
    verify_graph_files(&root, &files).await?;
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

pub fn verify(source: &Path) -> Result<Value> {
    let guard = lock_engagement(source, false)?;
    let root = locked_root(&guard)?;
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
    Ok(json!({"engagement_id":id,"files":files.len(),"format":manifest["format"]}))
}

pub async fn restore(source: &Path, destination: &Path) -> Result<Value> {
    let guard = lock_engagement(source, false)?;
    let root = locked_root(&guard)?;
    let stage = new_stage(&root, destination)?;
    let manifest = read_manifest(&root)?;
    let files = inventory(&payload(&root)?, Some(stage.path()))?;
    compare_manifest(&manifest, &files)?;
    compare_manifest(&manifest, &inventory(stage.path(), None)?)?;
    let id = inspect_closed(stage.path()).await?;
    verify_graph_files(stage.path(), &files).await?;
    ensure!(
        manifest["engagement_id"] == id,
        "restored identity mismatch"
    );
    publish(stage, destination)?;
    Ok(json!({"engagement_id":id,"files":files.len(),"format":manifest["format"]}))
}
