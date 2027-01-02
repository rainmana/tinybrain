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
pub(crate) const LABEL: &str = "NativeArtifactV1";
pub(crate) const EDGE: &str = "HAS_ORIGINAL";
const RECEIPT_FIELDS: [&str; 9] = [
    "key",
    "source",
    "sha256",
    "size",
    "acquired_ms",
    "dataset_parser",
    "dataset_meta",
    "feed_plan",
    "feed_checkpoint",
];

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

pub(crate) async fn record(client: &Client, owner: &str, id: &str) -> Result<Option<Value>> {
    let read = read_batch()
        .var_as(
            "rows",
            g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
                .out(Some(EDGE))
                .has_label(LABEL)
                .has("key", id)
                .limit(2)
                .values(RECEIPT_FIELDS.to_vec()),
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
    ensure!(row["key"] == id, "artifact identity mismatch");
    Ok(Some(receipt(owner, row)?))
}

/// Only inspect acquisition records. Verification of original bytes is explicit.
pub(crate) async fn datasets(
    client: &Client,
    owner: &str,
    after: Option<&str>,
    limit: usize,
    parser: Option<&str>,
) -> Result<Vec<Value>> {
    let mut page = g()
        .n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
        .out(Some(EDGE))
        .has_label(LABEL)
        .has_key("dataset_parser");
    if let Some(name) = parser {
        page = page.has("dataset_parser", name);
    }
    if let Some(key) = after {
        page = page.where_(Predicate::gt("key", key));
    }
    let read = read_batch()
        .var_as(
            "rows",
            page.order_by("key", Order::Asc)
                .limit(limit)
                .values(RECEIPT_FIELDS.to_vec()),
        )
        .returning(["rows"]);
    let result: Value = client.query(QueryRequest::read(read)).send().await?;
    let rows = result["rows"].as_array().context("invalid dataset page")?;
    let mut previous = after.unwrap_or_default();
    let mut receipts = Vec::with_capacity(rows.len());
    for row in rows {
        let key = row["key"].as_str().context("missing dataset identity")?;
        ensure!(key > previous, "duplicate or unordered dataset identity");
        previous = key;
        receipts.push(receipt(owner, row)?);
    }
    Ok(receipts)
}

fn validate_metadata(metadata: &str) -> Result<()> {
    let parsed: Value = serde_json::from_str(metadata).context("invalid dataset metadata")?;
    ensure!(parsed.is_object(), "expected a dataset metadata object");
    Ok(())
}

fn receipt(owner: &str, row: &Value) -> Result<Value> {
    let id = row["key"].as_str().context("missing artifact identity")?;
    store::validate_id(id)?;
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
    let mut receipt = json!({"format":"tinybrain.artifact.v1","engagement_id":owner,"artifact_id":id,
        "source":source,"bytes":bytes,"sha256":hash,"acquired_unix_ms":acquired});
    if let Some(parser) = row.get("dataset_parser") {
        ensure!(
            parser.as_str().is_some_and(|s| !s.is_empty()),
            "invalid dataset parser"
        );
        receipt["dataset_parser"] = parser.clone();
    }
    if let Some(metadata) = row.get("dataset_meta") {
        ensure!(
            row.get("dataset_parser").is_some(),
            "untyped dataset metadata"
        );
        validate_metadata(metadata.as_str().context("invalid dataset metadata")?)?;
        receipt["dataset_meta"] = metadata.clone();
    }
    for key in ["feed_plan", "feed_checkpoint"] {
        if let Some(value) = row.get(key) {
            ensure!(value.is_string(), "invalid feed receipt");
            receipt[key] = value.clone();
        }
    }
    Ok(receipt)
}

pub(crate) fn verified(dir: &Path, hash: &str, bytes: u64) -> Result<File> {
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

// A failed first put must leave a schema-1 notebook usable by old backup
// tools, which reject unknown top-level directories. Arm before root sync
// or stage creation can fail. Never remove a nonempty directory.
struct EmptyNamespace<'a>(&'a Path);
impl Drop for EmptyNamespace<'_> {
    fn drop(&mut self) {
        let _ = fs::remove_dir(self.0);
    }
}

struct Incoming(PathBuf);
impl Drop for Incoming {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

// A dangling symlink is an existing entry. Let the regular-file checks
// reject it and propagate inspection errors instead of assuming absence.
fn entry_exists(path: &Path) -> io::Result<bool> {
    match path.symlink_metadata() {
        Ok(_) => Ok(true),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(e),
    }
}

pub(crate) enum Input<'a> {
    Original(Option<File>),
    // The full source is backed up immediately. Only a validated, complete
    // index earns dataset_parser and becomes visible to dataset queries.
    Feed {
        file: File,
        plan: &'a str,
    },
    Dataset {
        parser: &'static str,
        metadata: Option<&'a str>,
        bytes: &'a [u8],
    },
}

impl Input<'_> {
    fn copy_to(self, output: impl Write, expected: Option<&str>) -> Result<(u64, String)> {
        let (bytes, hash) = match self {
            Self::Original(Some(file)) | Self::Feed { file, .. } => copy_and_hash(file, output)?,
            Self::Original(None) => stream_and_hash(io::stdin().lock(), output)?,
            Self::Dataset { bytes, .. } => stream_and_hash(bytes, output)?,
        };
        ensure!(
            expected.is_none_or(|h| h == hash),
            "original differs from expected SHA-256"
        );
        Ok((bytes, hash))
    }

    fn publish(self, dir: &Path, stage: PathBuf, expected: Option<&str>) -> Result<(u64, String)> {
        // On failure, close the file before attempting to remove it.
        let incoming;
        let mut output = File::create_new(&stage)?;
        incoming = Incoming(stage);
        let (bytes, hash) = self.copy_to(&mut output, expected)?;
        output.sync_all()?;
        drop(output);
        let target = dir.join(&hash);
        if entry_exists(&target)? {
            // Do not leave a staging file for a checkpoint-only resume.
            fs::remove_file(&incoming.0)?;
        } else {
            platform::install_new(&incoming.0, &target)?;
        }
        Ok((bytes, hash))
    }
}

/// Read only an explicitly imported dataset. Bound and verify the same
/// bytes the parser will see, even if the underlying file was replaced.
pub(crate) fn dataset_bytes(
    root: &Path,
    receipt: &Value,
    parsers: &[&str],
    max_bytes: u64,
) -> Result<Vec<u8>> {
    use std::io::Read;
    ensure!(
        receipt["dataset_parser"]
            .as_str()
            .is_some_and(|parser| parsers.contains(&parser)),
        "not a {} snapshot",
        parsers.join(" or ")
    );
    let hash = receipt["sha256"].as_str().context("missing digest")?;
    let size = receipt["bytes"].as_u64().context("missing byte count")?;
    ensure!(size <= max_bytes, "snapshot too large");
    let input = platform::child_file(&root.join(DIR), &[], hash)?;
    let mut bytes = Vec::new();
    input.take(size + 1).read_to_end(&mut bytes)?;
    ensure!(
        bytes.len() as u64 == size && store::sha256_hex(&bytes) == hash,
        "snapshot integrity mismatch"
    );
    Ok(bytes)
}

/// Caller holds the exclusive engagement lock.
pub(crate) async fn put(
    root: &Path,
    id: &str,
    source: &str,
    input: Input<'_>,
    expected: Option<&str>,
) -> Result<Value> {
    store::validate_id(id)?;
    store::validate_source(source)?;
    ensure!(expected.is_none_or(is_digest), "invalid expected SHA-256");
    let (parser, metadata, plan) = match &input {
        Input::Original(_) => (None, None, None),
        Input::Feed { plan, .. } => (None, None, Some(*plan)),
        Input::Dataset {
            parser, metadata, ..
        } => {
            ensure!(!parser.is_empty(), "invalid dataset parser");
            if let Some(data) = metadata {
                validate_metadata(data)?;
            }
            (Some(*parser), *metadata, None)
        }
    };

    let (owner, previous) =
        store::inspect(root, async |reader, owner| record(reader, owner, id).await).await?;
    // A feed caller already streamed and hashed this input before locking.
    // Do not stage another multi-gigabyte copy on a retry. The feed reader
    // verifies the stored original again before it trusts a checkpoint.
    if let (Some(prior), Some(plan)) = (&previous, plan) {
        ensure!(
            prior["source"] == source
                && prior["sha256"].as_str() == expected
                && prior["feed_plan"] == plan,
            "feed ID already refers to different evidence, source or parser"
        );
        let mut receipt = prior.clone();
        receipt["created"] = json!(false);
        return Ok(receipt);
    }
    let dir = directory(root, previous.is_none())?.context("missing native artifact directory")?;
    let _cleanup = previous.is_none().then(|| EmptyNamespace(&dir));
    #[cfg(unix)]
    if previous.is_none() {
        File::open(root)?.sync_all()?;
    }
    let stage = dir.join(PART);
    if entry_exists(&stage)? {
        drop(platform::regular(&stage)?);
        fs::remove_file(&stage)?;
    }
    // A receipt or an explicit digest can identify an already published
    // object before we consume the stream, including after a crash between
    // rename and graph commit. Neither is proof of the bytes on either side.
    let reuse = previous.is_some()
        || match expected {
            Some(hash) => entry_exists(&dir.join(hash))?,
            None => false,
        };
    let (bytes, hash) = if reuse {
        input.copy_to(io::sink(), expected)?
    } else {
        input.publish(&dir, stage, expected)?
    };
    if let Some(mut receipt) = previous {
        ensure!(
            receipt["source"] == source
                && receipt["sha256"] == hash
                && receipt["bytes"] == bytes
                && receipt["feed_plan"].as_str() == plan
                && receipt["dataset_parser"].as_str() == parser,
            "artifact ID already refers to different evidence or source or parser"
        );
        ensure!(
            receipt["dataset_meta"].as_str() == metadata,
            "artifact ID already refers to different dataset metadata"
        );
        verified(&dir, &hash, bytes)?;
        receipt["created"] = json!(false);
        return Ok(receipt);
    }
    verified(&dir, &hash, bytes)?;
    #[cfg(unix)]
    File::open(&dir)?.sync_all()?;
    let acquired = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)?
        .as_millis()
        .to_string();
    let size = bytes.to_string();
    let mut properties = vec![
        ("key", id),
        ("source", source),
        ("sha256", &hash),
        ("size", &size),
        ("acquired_ms", &acquired),
    ];
    if let Some(parser) = parser {
        properties.push(("dataset_parser", parser));
    }
    if let Some(data) = metadata {
        properties.push(("dataset_meta", data));
    }
    if let Some(plan) = plan {
        properties.push(("feed_plan", plan));
    }
    let write = write_batch()
        .var_as("original", g().add_n(LABEL, properties))
        .var_as(
            "owned",
            g().n_with_label_where(
                "TinybrainEngagement",
                SourcePredicate::eq("id", owner.as_str()),
            )
            .set_property("schema", SCHEMA)
            .add_e(EDGE, NodeRef::var("original"), Vec::<(&str, &str)>::new())
            .count(),
        )
        .returning(["owned"]);
    // Open the engine writer only after verified bytes have been published.
    store::with_writer(root, store::WriteKind::Artifact, async |client| {
        let saved: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(saved["owned"] == 1, "unexpected artifact ownership count");
        let mut receipt = record(client, &owner, id)
            .await?
            .context("missing committed artifact")?;
        receipt["created"] = json!(true);
        Ok(receipt)
    })
    .await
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
    if let Command::Put {
        id,
        file,
        source,
        sha256,
    } = command
    {
        let input = Input::Original(file.as_deref().map(platform::regular).transpose()?);
        let receipt = put(&root, &id, &source, input, sha256.as_deref()).await?;
        writeln!(io::stdout().lock(), "{receipt}")?;
        return Ok(());
    }
    let (_, result) = store::inspect(&root, async |client, owner| match command {
        Command::Put { .. } => unreachable!(),
        Command::Reconcile => Ok(Some(reconcile(&root, client, owner).await?)),
        Command::Verify { ref id } | Command::Get { ref id } => {
            let (receipt, mut input) = open_verified(&root, client, owner, id).await?;
            if matches!(command, Command::Get { .. }) {
                let mut out = io::stdout().lock();
                io::copy(&mut input, &mut out)?;
                out.flush()?;
                return Ok(None);
            }
            Ok(Some(receipt))
        }
    })
    .await?;
    if let Some(receipt) = result {
        writeln!(io::stdout().lock(), "{receipt}")?;
    }
    Ok(())
}
