//! Immutable originals stored outside the engine, with engagement-owned acquisition records.
use crate::{
    migration::{copy_and_hash, files::is_digest, stream_and_hash},
    platform, store,
};
use anyhow::{Context, Result, ensure};
use clap::Subcommand;
use helix_db::{Client, dsl::prelude::*};
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::{self, File},
    io::{self, Seek, Write},
    path::{Path, PathBuf},
    time::SystemTime,
};

pub(crate) const DIR: &str = "originals-v1";
pub(crate) const SCHEMA: &str = "2";
const PART: &str = ".incoming";
const LABEL: &str = "NativeArtifactV1";
const EDGE: &str = "HAS_ORIGINAL";

#[derive(Subcommand)]
pub(crate) enum Command {
    /// Stream an original into immutable storage. The ID identifies this acquisition.
    Put {
        id: String,
        /// Read a regular file. Omit to stream stdin.
        #[arg(long)]
        file: Option<PathBuf>,
        #[arg(long)]
        source: String,
        /// Expected lowercase SHA-256 of the original.
        #[arg(long)]
        sha256: Option<String>,
    },
    /// Recompute the digest and print the acquisition record.
    Verify { id: String },
    /// Verify the full original before streaming its bytes to stdout.
    Get { id: String },
    /// Compare graph references with stored files; report interruptions and integrity errors.
    Reconcile,
}

fn directory(root: &Path, create: bool) -> Result<Option<PathBuf>> {
    let dir = root.join(DIR);
    if create {
        match fs::create_dir(&dir) {
            Ok(()) => (),
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => (),
            Err(e) => return Err(e.into()),
        }
        #[cfg(unix)]
        File::open(root)?.sync_all()?;
    }
    match dir.symlink_metadata() {
        Ok(meta) => {
            ensure!(
                meta.is_dir() && !platform::is_link(&meta),
                "invalid native artifact directory"
            );
            Ok(Some(dir))
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e.into()),
    }
}

async fn record(client: &Client, owner: &str, id: &str) -> Result<Option<Value>> {
    let read = read_batch()
        .var_as(
            "rows",
            g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
                .out(Some(EDGE))
                .has_label(LABEL)
                .has("key", id)
                .limit(2)
                .values(vec!["key", "source", "sha256", "size", "acquired_ms"]),
        )
        .returning(["rows"]);
    let result: Value = client.query(QueryRequest::read(read)).send().await?;
    let rows = result["rows"]
        .as_array()
        .context("invalid acquisition query")?;
    let [row] = rows.as_slice() else {
        ensure!(rows.is_empty(), "duplicate artifact identity");
        return Ok(None);
    };
    let hash = row["sha256"]
        .as_str()
        .filter(|s| is_digest(s))
        .context("invalid artifact digest")?;
    let bytes: u64 = row["size"]
        .as_str()
        .context("missing artifact length")?
        .parse()?;
    let acquired: u64 = row["acquired_ms"]
        .as_str()
        .context("missing acquisition time")?
        .parse()?;
    let source = row["source"]
        .as_str()
        .context("missing acquisition source")?;
    Ok(Some(
        json!({"format":"tinybrain.artifact.v1","engagement_id":owner,"artifact_id":id,
        "source":source,"bytes":bytes,"sha256":hash,"acquired_unix_ms":acquired}),
    ))
}

fn verified(dir: &Path, hash: &str, bytes: u64) -> Result<File> {
    let mut file = platform::child_file(dir, &[], hash)?;
    ensure!(
        copy_and_hash(file.try_clone()?, io::sink())? == (bytes, hash.to_owned()),
        "native artifact integrity mismatch"
    );
    file.rewind()?;
    Ok(file)
}

/// Resolve a citation inside this engagement and verify its original bytes under the caller's lock.
pub(crate) async fn open_verified(
    root: &Path,
    client: &Client,
    owner: &str,
    id: &str,
) -> Result<(Value, File)> {
    store::validate_id(id)?;
    let receipt = record(client, owner, id)
        .await?
        .context("artifact not found")?;
    let input = verified(
        &root.join(DIR),
        receipt["sha256"].as_str().context("missing digest")?,
        receipt["bytes"].as_u64().context("missing byte count")?,
    )?;
    Ok((receipt, input))
}

struct Incoming(PathBuf);
impl Drop for Incoming {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
        // An unsuccessful first put must leave a schema-1 notebook usable by
        // old backup tools, which reject unknown top-level directories.
        if let Some(dir) = self.0.parent() {
            let _ = fs::remove_dir(dir); // only succeeds if the namespace is empty
        }
    }
}

async fn put(
    root: &Path,
    owner: &str,
    id: &str,
    source: &str,
    file: Option<&Path>,
    expected: Option<&str>,
) -> Result<Value> {
    store::validate_id(id)?;
    store::validate_source(source)?;
    ensure!(expected.is_none_or(is_digest), "invalid expected SHA-256");
    let input = file.map(platform::regular).transpose()?;
    let reader = Client::open_reader(store::disk(root)).await?;
    let prior = record(&reader, owner, id).await;
    let previous = store::close_after(reader, prior).await?;
    let dir = directory(root, true)?.context("missing native artifact directory")?;
    let stage = dir.join(PART);
    if stage.symlink_metadata().is_ok() {
        drop(platform::regular(&stage)?);
        fs::remove_file(&stage)?;
    }
    let incoming;
    let mut output = File::create_new(&stage)?;
    incoming = Incoming(stage);
    let (bytes, hash) = match input {
        Some(file) => copy_and_hash(file, &mut output)?,
        None => stream_and_hash(io::stdin().lock(), &mut output)?,
    };
    ensure!(
        expected.is_none_or(|h| h == hash),
        "original differs from expected SHA-256"
    );
    if let Some(mut receipt) = previous {
        ensure!(
            receipt["source"] == source && receipt["sha256"] == hash && receipt["bytes"] == bytes,
            "artifact ID already refers to different evidence or source"
        );
        verified(&dir, &hash, bytes)?;
        receipt["created"] = json!(false);
        drop(output);
        return Ok(receipt);
    }
    output.sync_all()?;
    drop(output);
    let target = dir.join(&hash);
    match target.symlink_metadata() {
        Err(e) if e.kind() == io::ErrorKind::NotFound => {
            platform::install_new(&incoming.0, &target)?
        }
        Err(e) => return Err(e.into()),
        Ok(_) => (),
    }
    verified(&dir, &hash, bytes)?;
    #[cfg(unix)]
    File::open(&dir)?.sync_all()?;
    let acquired = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)?
        .as_millis()
        .to_string();
    let size = bytes.to_string();
    let write = write_batch()
        .var_as(
            "original",
            g().add_n(
                LABEL,
                vec![
                    ("key", id),
                    ("source", source),
                    ("sha256", &hash),
                    ("size", &size),
                    ("acquired_ms", &acquired),
                ],
            ),
        )
        .var_as(
            "owned",
            g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
                .set_property("schema", SCHEMA)
                .add_e(EDGE, NodeRef::var("original"), Vec::<(&str, &str)>::new())
                .count(),
        )
        .returning(["owned"]);
    // Open the engine writer only after verified bytes have been published.
    let client = Client::open(store::disk(root)).await?;
    let result = async {
        let saved: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(saved["owned"] == 1, "unexpected artifact ownership count");
        let mut receipt = record(&client, owner, id)
            .await?
            .context("missing committed artifact")?;
        receipt["created"] = json!(true);
        Ok(receipt)
    }
    .await;
    store::close_after(client, result).await
}

pub(crate) async fn references(client: &Client) -> Result<BTreeMap<String, u64>> {
    let mut blobs = BTreeMap::new();
    let mut after = String::new();
    loop {
        let query = read_batch()
            .var_as(
                "blobs",
                g().n_with_label("TinybrainEngagement")
                    .out(Some(EDGE))
                    .has_label(LABEL)
                    .where_(Predicate::gt("key", after.clone()))
                    .order_by("key", Order::Asc)
                    .limit(256)
                    .values(vec!["key", "sha256", "size"]),
            )
            .returning(["blobs"]);
        let response: Value = client.query(QueryRequest::read(query)).send().await?;
        let page = response["blobs"]
            .as_array()
            .context("invalid native artifact references")?;
        for row in page {
            let key = row["key"]
                .as_str()
                .context("missing native artifact identity")?;
            ensure!(
                key > after.as_str(),
                "duplicate or unordered artifact identity"
            );
            after = key.to_owned();
            let hash = row["sha256"]
                .as_str()
                .filter(|s| is_digest(s))
                .context("invalid native artifact reference")?;
            let bytes = row["size"]
                .as_str()
                .context("missing artifact length")?
                .parse()?;
            ensure!(
                blobs
                    .insert(hash.to_owned(), bytes)
                    .is_none_or(|n| n == bytes),
                "conflicting artifact lengths"
            );
        }
        if page.len() < 256 {
            break;
        }
    }
    Ok(blobs)
}

async fn reconcile(root: &Path, client: &Client, owner: &str) -> Result<Value> {
    let mut missing = references(client).await?;
    let mut orphans = BTreeSet::new();
    let mut corrupt = BTreeSet::new();
    let mut verified_count = 0;
    let mut staged = false;
    if let Some(dir) = directory(root, false)? {
        for entry in fs::read_dir(&dir)? {
            let entry = entry?;
            let name = entry
                .file_name()
                .into_string()
                .map_err(|_| anyhow::anyhow!("invalid artifact filename"))?;
            let input = platform::child_file(&dir, &[], &name)?;
            if name == PART {
                staged = true;
                continue;
            }
            ensure!(is_digest(&name), "unexpected native artifact filename");
            let (bytes, actual) = copy_and_hash(input, io::sink())?;
            let size = missing.remove(&name);
            if actual != name || size.is_some_and(|n| n != bytes) {
                corrupt.insert(name.clone());
            } else if size.is_some() {
                verified_count += 1;
            }
            if size.is_none() {
                orphans.insert(name);
            }
        }
    }
    Ok(
        json!({"engagement_id":owner,"verified_blobs":verified_count,
        "clean": !staged && missing.is_empty() && corrupt.is_empty() && orphans.is_empty(),
        "staged":staged,"missing":missing.into_keys().collect::<Vec<_>>(),"corrupt":corrupt,"orphans":orphans}),
    )
}

pub(crate) async fn execute(path: &Path, command: Command) -> Result<()> {
    let writing = matches!(command, Command::Put { .. });
    let guard = platform::lock_engagement(path, writing)?;
    let root = platform::locked_root(&guard)?;
    let owner = store::inspect_closed(&root).await?;
    if let Command::Put {
        id,
        file,
        source,
        sha256,
    } = command
    {
        let receipt = put(
            &root,
            &owner,
            &id,
            &source,
            file.as_deref(),
            sha256.as_deref(),
        )
        .await?;
        writeln!(io::stdout().lock(), "{receipt}")?;
        return Ok(());
    }
    let client = Client::open_reader(store::disk(&root)).await?;
    let result: Result<Option<Value>> = async {
        match command {
            Command::Put { .. } => unreachable!(),
            Command::Reconcile => Ok(Some(reconcile(&root, &client, &owner).await?)),
            Command::Verify { ref id } | Command::Get { ref id } => {
                let (receipt, mut input) = open_verified(&root, &client, &owner, id).await?;
                if matches!(command, Command::Get { .. }) {
                    let mut out = io::stdout().lock();
                    io::copy(&mut input, &mut out)?;
                    out.flush()?;
                    return Ok(None);
                }
                Ok(Some(receipt))
            }
        }
    }
    .await;
    if let Some(receipt) = store::close_after(client, result).await? {
        writeln!(io::stdout().lock(), "{receipt}")?;
    }
    Ok(())
}
